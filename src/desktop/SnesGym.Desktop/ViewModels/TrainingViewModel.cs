using System.Collections.ObjectModel;
using System.ComponentModel;
using System.Diagnostics;
using System.Globalization;
using System.Text.Json;
using System.Text.Json.Nodes;
using Avalonia.Threading;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using SnesGym.Desktop.Engine;

namespace SnesGym.Desktop.ViewModels;

/// <summary>
/// Acompanha o treino do jogo escolhido pelos arquivos que o motor grava e ajusta pesos das recompensas ao vivo:
/// cada mudança vai para o game.json e o treino aplica no passo seguinte.
/// </summary>
public sealed partial class TrainingViewModel : ObservableObject, IDisposable
{
    private const int SmoothWindow = 20;
    private static readonly CultureInfo Pt = CultureInfo.GetCultureInfo("pt-BR");

    private readonly EngineInfo engine;
    private readonly string dataHome;
    private readonly DispatcherTimer timer;
    private readonly DispatcherTimer applyTimer;
    private readonly List<EpisodeRecord> episodes = [];
    private readonly List<UpdateRecord> updates = [];
    private JsonlTail<EpisodeRecord>? episodeTail;
    private JsonlTail<UpdateRecord>? updateTail;
    private JsonlTail<RewardChange>? changeTail;
    private DateTime liveStamp;
    private DateTime gameStamp;
    private RunMeta? meta;
    private GameEntry? game;
    private Dictionary<string, string> termLabels = [];

    public TrainingViewModel(EngineInfo engine, string? dataHome = null, bool autoRefresh = true)
    {
        this.engine = engine;
        this.dataHome = dataHome ?? EngineLocator.DataHome();
        timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(700) };
        timer.Tick += (_, _) => Refresh();
        applyTimer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(400) };
        applyTimer.Tick += (_, _) =>
        {
            applyTimer.Stop();
            ApplyTuning();
        };
        if (autoRefresh)
        {
            timer.Start();
        }
    }

    public DecisionViewModel Decision { get; } = new();
    public LiveFrameViewModel Frame { get; } = new();
    public ObservableCollection<RewardItem> Tuning { get; } = [];
    public ObservableCollection<TermRow> TermAverages { get; } = [];
    public int[] MinuteOptions { get; } = [10, 30, 60, 120, 240];

    [ObservableProperty] private int selectedMinutes = 30;
    [ObservableProperty] private bool resumeChampion = true;
    [ObservableProperty] [NotifyPropertyChangedFor(nameof(HasRun))] private string? runDir;
    [ObservableProperty] private string runTitle = "";
    [ObservableProperty] [NotifyPropertyChangedFor(nameof(CanStart), nameof(StatusText))] private bool isRunning;
    [ObservableProperty] [NotifyPropertyChangedFor(nameof(CanStart))] private bool isStarting;
    [ObservableProperty] [NotifyPropertyChangedFor(nameof(HasError))] private string? error;
    [ObservableProperty] private string episodesText = "–";
    [ObservableProperty] private string timestepsText = "–";
    [ObservableProperty] private string bestText = "–";
    [ObservableProperty] private string outcomesText = "–";
    [ObservableProperty] private string updateText = "";
    [ObservableProperty] private string endText = "";
    [ObservableProperty] private string tuningText = "";
    [ObservableProperty] private string progressTitle = "PROGRESSO POR EPISÓDIO";
    [ObservableProperty] private IReadOnlyList<double> progressSeries = [];
    [ObservableProperty] private IReadOnlyList<double> progressSmoothed = [];
    [ObservableProperty] private IReadOnlyList<double> rewardSeries = [];
    [ObservableProperty] private IReadOnlyList<double> rewardSmoothed = [];
    [ObservableProperty] private IReadOnlyList<double> entropySeries = [];

    public bool HasGame => game is not null;
    public bool HasRun => RunDir is not null;
    public bool HasError => Error is not null;
    public bool CanStart => HasGame && !IsRunning && !IsStarting;
    public string GameName => game?.Name ?? "";
    public string StatusText => IsRunning ? "Treinando" : HasRun ? "Parado" : "Sem treino";

    public void SetGame(GameEntry? next)
    {
        game = next;
        OnPropertyChanged(nameof(HasGame));
        OnPropertyChanged(nameof(CanStart));
        OnPropertyChanged(nameof(GameName));
        IsStarting = false;
        Error = null;
        LoadRun(null);
        LoadTuning();
        Refresh();
    }

    public void Refresh()
    {
        if (game is null)
        {
            return;
        }
        try
        {
            var latest = RunFiles.LatestRun(dataHome, game.Id);
            if (latest != RunDir)
            {
                LoadRun(latest);
            }
            if (!applyTimer.IsEnabled && File.Exists(game.Path) && File.GetLastWriteTimeUtc(game.Path) != gameStamp)
            {
                LoadTuning();
            }
            if (RunDir is null)
            {
                return;
            }
            var newEpisodes = episodeTail!.ReadNew();
            if (newEpisodes.Count > 0)
            {
                episodes.AddRange(newEpisodes);
                RebuildEpisodes();
            }
            var newUpdates = updateTail!.ReadNew();
            if (newUpdates.Count > 0)
            {
                updates.AddRange(newUpdates);
                EntropySeries = updates.Select(u => -u.EntropyLoss).ToList();
                var u = updates[^1];
                UpdateText = $"{updates.Count} atualizações, entropia {(-u.EntropyLoss).ToString("0.00", Pt)}, " +
                             $"KL {u.ApproxKl.ToString("0.0000", Pt)}";
            }
            if (changeTail!.ReadNew() is { Count: > 0 } changes)
            {
                var c = changes[^1];
                TuningText = $"Revisão {c.Revision} aplicada no passo {c.Timesteps.ToString("N0", Pt)}.";
            }
            ReadLive();
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or JsonException)
        {
            Error = $"Falha ao ler o treino: {ex.Message}";
        }
    }

    private void LoadRun(string? dir)
    {
        RunDir = dir;
        episodes.Clear();
        updates.Clear();
        liveStamp = default;
        Frame.Clear();
        ProgressSeries = ProgressSmoothed = RewardSeries = RewardSmoothed = EntropySeries = [];
        TermAverages.Clear();
        EpisodesText = TimestepsText = BestText = OutcomesText = "–";
        UpdateText = EndText = TuningText = "";
        IsRunning = false;
        if (dir is null)
        {
            RunTitle = "";
            return;
        }
        meta = RunFiles.ReadJson<RunMeta>(Path.Combine(dir, "meta.json"));
        termLabels = meta?.Rewards.ToDictionary(r => r.Key, r => r.Value.Label) ?? [];
        ProgressTitle = $"Progresso por episódio ({(meta?.ProgressLabel is { Length: > 0 } l ? l : "progresso")})";
        episodeTail = new JsonlTail<EpisodeRecord>(Path.Combine(dir, "episodes.jsonl"));
        updateTail = new JsonlTail<UpdateRecord>(Path.Combine(dir, "updates.jsonl"));
        changeTail = new JsonlTail<RewardChange>(Path.Combine(dir, "reward-changes.jsonl"));
        RunTitle = meta is null
            ? Path.GetFileName(dir)
            : $"{meta.Run}, {meta.MinutesBudget.ToString("0", Pt)} min, " +
              (meta.ResumedFrom is null ? "do zero" : "continuando " + Path.GetFileName(meta.ResumedFrom));
    }

    private void RebuildEpisodes()
    {
        ProgressSeries = episodes.Select(e => e.Progress).ToList();
        ProgressSmoothed = Smooth(ProgressSeries);
        RewardSeries = episodes.Select(e => e.Reward).ToList();
        RewardSmoothed = Smooth(RewardSeries);
        EpisodesText = episodes.Count.ToString("N0", Pt);
        var best = episodes.MaxBy(e => e.Progress)!;
        BestText = $"{best.Progress.ToString("0.#", Pt)} no episódio {best.Episode.ToString("N0", Pt)}, {OutcomeName(best.Outcome)}";
        var recent = episodes.TakeLast(SmoothWindow).ToList();
        OutcomesText = string.Join(", ", recent.GroupBy(e => e.Outcome).OrderByDescending(g => g.Count())
            .Select(g => OutcomeCount(g.Key, g.Count())));
        TermAverages.Clear();
        foreach (var (key, avg) in recent.SelectMany(e => e.Terms).GroupBy(t => t.Key)
                     .Select(g => (g.Key, g.Sum(t => t.Value) / recent.Count)).OrderByDescending(t => t.Item2))
        {
            TermAverages.Add(new TermRow(termLabels.GetValueOrDefault(key, key), avg.ToString("+0.00;-0.00", Pt), avg < 0, avg > 0));
        }
    }

    private static string OutcomeCount(string outcome, int count) => count == 1
        ? $"1 {OutcomeName(outcome)}"
        : $"{count} " + outcome switch
        {
            "finished" => "terminaram",
            "failed" => "falharam",
            "timeout" => "travaram",
            "truncated" => "esgotaram o tempo",
            _ => outcome,
        };

    private static string OutcomeName(string outcome) => outcome switch
    {
        "finished" => "terminou",
        "failed" => "falhou",
        "timeout" => "travou",
        "truncated" => "tempo esgotado",
        _ => outcome,
    };

    private static List<double> Smooth(IReadOnlyList<double> s)
    {
        var result = new List<double>(s.Count);
        double sum = 0;
        for (var i = 0; i < s.Count; i++)
        {
            sum += s[i];
            if (i >= SmoothWindow)
            {
                sum -= s[i - SmoothWindow];
            }
            result.Add(sum / Math.Min(i + 1, SmoothWindow));
        }
        return result;
    }

    private void ReadLive()
    {
        var path = Path.Combine(RunDir!, "live.json");
        var end = RunFiles.ReadJson<RunEnd>(Path.Combine(RunDir!, "report.json"));
        EndText = end switch
        {
            null => "",
            { Error: { Length: > 0 } err } => $"Terminou por erro aos {end.Minutes.ToString("0.#", Pt)} min (modelo salvo): {err}",
            { StoppedByUser: true } => $"Parado aos {end.Minutes.ToString("0.#", Pt)} min; modelo salvo.",
            _ => $"Terminou o orçamento ({end.Minutes.ToString("0.#", Pt)} min); modelo salvo.",
        };
        if (!File.Exists(path))
        {
            IsRunning = false;
            return;
        }
        var stamp = File.GetLastWriteTimeUtc(path);
        IsRunning = end is null && DateTime.UtcNow - stamp < TimeSpan.FromSeconds(10);
        if (stamp == liveStamp || RunFiles.ReadJson<LiveTraining>(path) is not { } live)
        {
            return;
        }
        liveStamp = stamp;
        IsStarting = false;
        Frame.Update(live.RawPng, live.NetPng, live.Viewport);
        Decision.Update(live, termLabels, meta?.ProgressLabel ?? "");
        TimestepsText = $"{live.Timesteps.ToString("N0", Pt)} passos, {live.StepsPerSecond.ToString("0", Pt)}/s";
        if (live.RewardError is { Length: > 0 } problem)
        {
            TuningText = $"Mudança recusada pelo treino (segue a anterior): {problem}";
        }
    }

    private void LoadTuning()
    {
        foreach (var item in Tuning)
        {
            item.PropertyChanged -= OnTuningChanged;
        }
        Tuning.Clear();
        if (game is null || !File.Exists(game.Path))
        {
            return;
        }
        try
        {
            var doc = GameDocument.Load(game.Path);
            gameStamp = File.GetLastWriteTimeUtc(game.Path);
            foreach (var obj in (doc.Root["rewards"] as JsonArray ?? []).OfType<JsonObject>())
            {
                var item = new RewardItem(obj);
                item.PropertyChanged += OnTuningChanged;
                Tuning.Add(item);
            }
        }
        catch (Exception ex) when (ex is IOException or JsonException or FormatException)
        {
            Error = $"Não deu para ler as recompensas: {ex.Message}";
        }
    }

    private void OnTuningChanged(object? sender, PropertyChangedEventArgs e)
    {
        if (e.PropertyName is nameof(RewardItem.Weight) or nameof(RewardItem.Enabled))
        {
            applyTimer.Stop();
            applyTimer.Start();
        }
    }

    /// <summary>Relê o arquivo e troca só peso e liga/desliga, para não desfazer o que outra tela mudou.</summary>
    internal void ApplyTuning()
    {
        if (game is null)
        {
            return;
        }
        try
        {
            var doc = GameDocument.Load(game.Path);
            var byId = Tuning.ToDictionary(t => t.Id);
            foreach (var obj in (doc.Root["rewards"] as JsonArray ?? []).OfType<JsonObject>())
            {
                if (byId.TryGetValue(GameDocument.Text(obj, "id"), out var item))
                {
                    item.ApplyTuning(obj);
                }
            }
            doc.Save();
            gameStamp = File.GetLastWriteTimeUtc(game.Path);
            TuningText = IsRunning ? "Enviado ao treino; aplica no passo seguinte." : "Salvo; vale para o próximo treino.";
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or JsonException or FormatException)
        {
            TuningText = $"Não salvou: {ex.Message}";
        }
    }

    [RelayCommand]
    private void Start()
    {
        if (!CanStart || game is null)
        {
            return;
        }
        if (!engine.IsReady)
        {
            Error = engine.Problem;
            return;
        }
        Error = null;
        var args = new List<string> { "train", game.Id, "--minutes", SelectedMinutes.ToString(CultureInfo.InvariantCulture) };
        if (ResumeChampion && File.Exists(Path.Combine(Path.GetDirectoryName(game.Path)!, "rival", "champion.zip")))
        {
            args.AddRange(["--resume", "champion"]);
        }
        try
        {
            using var _ = Process.Start(EngineProcess.Detached(engine, args));
            IsStarting = true;
        }
        catch (System.ComponentModel.Win32Exception ex)
        {
            Error = $"O treino não abriu: {ex.Message}";
        }
    }

    [RelayCommand]
    private void Stop()
    {
        if (RunDir is not null)
        {
            File.WriteAllText(Path.Combine(RunDir, "stop"), "pedido pelo app");
        }
    }

    public void Dispose()
    {
        timer.Stop();
        if (applyTimer.IsEnabled)
        {
            applyTimer.Stop();
            ApplyTuning();
        }
    }
}
