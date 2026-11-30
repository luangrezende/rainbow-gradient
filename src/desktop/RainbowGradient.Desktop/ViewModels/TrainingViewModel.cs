using System.Diagnostics;
using System.Globalization;
using Avalonia.Threading;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using RainbowGradient.Desktop.Engine;
using RainbowGradient.Desktop.Views;

namespace RainbowGradient.Desktop.ViewModels;

/// <summary>Acompanha o treino lendo os arquivos que o motor grava; iniciar e parar também passam por eles.</summary>
public sealed partial class TrainingViewModel : ObservableObject, IDisposable
{
    private const int SmoothWindow = 20;
    private static readonly CultureInfo Pt = CultureInfo.GetCultureInfo("pt-BR");

    private readonly EngineInfo engine;
    private readonly string dataHome;
    private readonly DispatcherTimer timer;
    private readonly List<EpisodeRecord> episodes = [];
    private readonly List<UpdateRecord> updates = [];
    private JsonlTail<EpisodeRecord>? episodeTail;
    private JsonlTail<UpdateRecord>? updateTail;
    private DateTime liveStamp;
    private int historyCount;
    private RunMeta? meta;

    public TrainingViewModel(EngineInfo engine, string? dataHome = null, bool autoRefresh = true)
    {
        this.engine = engine;
        this.dataHome = dataHome ?? RunFiles.DataHome();
        timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(700) };
        timer.Tick += (_, _) => Refresh();
        if (autoRefresh)
        {
            timer.Start();
        }
        Refresh();
    }

    public DecisionViewModel Decision { get; } = new();
    public int[] MinuteOptions { get; } = [10, 30, 60, 120];

    [ObservableProperty] private int selectedMinutes = 30;
    [ObservableProperty] private bool resumeFromLatest = true;
    [ObservableProperty] [NotifyPropertyChangedFor(nameof(HasRun))] private string? runDir;
    [ObservableProperty] private string runTitle = "Nenhum treino ainda";
    [ObservableProperty] private string runDetail = "";
    [ObservableProperty] [NotifyPropertyChangedFor(nameof(CanStart), nameof(StatusText))] private bool isRunning;
    [ObservableProperty] private bool isStarting;
    [ObservableProperty] [NotifyPropertyChangedFor(nameof(HasError))] private string? error;
    [ObservableProperty] private string episodesText = "–";
    [ObservableProperty] private string episodesDetail = "";
    [ObservableProperty] private string timestepsText = "–";
    [ObservableProperty] private string bestText = "–";
    [ObservableProperty] private string recentText = "–";
    [ObservableProperty] private string updateText = "–";
    [ObservableProperty] private string endText = "";
    [ObservableProperty] private IReadOnlyList<double> checkpointSeries = [];
    [ObservableProperty] private IReadOnlyList<double> checkpointSmoothed = [];
    [ObservableProperty] private IReadOnlyList<double> rewardSeries = [];
    [ObservableProperty] private IReadOnlyList<double> rewardSmoothed = [];
    [ObservableProperty] private IReadOnlyList<double> entropySeries = [];
    [ObservableProperty] private IReadOnlyList<double> offroadSeries = [];
    [ObservableProperty] private IReadOnlyList<double> offroadSmoothed = [];
    [ObservableProperty] [NotifyPropertyChangedFor(nameof(HasOffroad))] private string offroadText = "";

    public bool HasOffroad => OffroadText.Length > 0;
    [ObservableProperty] private IReadOnlyList<ChartReference> baselineRefs = [];

    public bool HasRun => RunDir is not null;
    public bool HasError => Error is not null;
    public bool CanStart => !IsRunning && !IsStarting;
    public string StatusText => IsRunning ? "Treinando agora" : HasRun ? "Parado" : "Sem treino";

    public void Refresh()
    {
        try
        {
            var latest = RunFiles.LatestRun(dataHome);
            if (latest != RunDir)
            {
                LoadRun(latest);
            }
            if (RunDir is null)
            {
                return;
            }
            var newEpisodes = episodeTail!.ReadNew();
            var newUpdates = updateTail!.ReadNew();
            if (newEpisodes.Count > 0)
            {
                episodes.AddRange(newEpisodes);
                RebuildEpisodeSeries();
            }
            if (newUpdates.Count > 0)
            {
                updates.AddRange(newUpdates);
                EntropySeries = updates.Select(u => -u.EntropyLoss).ToList();
                var u = updates[^1];
                UpdateText = $"{updates.Count} atualizações · entropia {(-u.EntropyLoss).ToString("0.00", Pt)} · " +
                             $"perda do valor {u.ValueLoss.ToString("0.000", Pt)} · KL {u.ApproxKl.ToString("0.0000", Pt)}";
            }
            ReadLive();
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or System.Text.Json.JsonException)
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
        if (dir is null)
        {
            return;
        }
        meta = RunFiles.ReadJson<RunMeta>(Path.Combine(dir, "meta.json"));
        var earlierRuns = LoadHistory(meta);
        historyCount = episodes.Count;
        episodeTail = new JsonlTail<EpisodeRecord>(Path.Combine(dir, "episodes.jsonl"));
        updateTail = new JsonlTail<UpdateRecord>(Path.Combine(dir, "updates.jsonl"));
        RunTitle = meta is null ? Path.GetFileName(dir) : $"{meta.Game} · {meta.Track} · {meta.Method}";
        RunDetail = meta is null ? "" :
            $"run {meta.Run} · orçamento {meta.MinutesBudget.ToString("0", Pt)} min" +
            (meta.RewardWeights.TryGetValue("offroad", out var sand) ? $" · areia {sand.ToString("0.00", Pt)} por passo" : "") +
            (meta.RewardWeights.TryGetValue("offroad_progress", out var paid) && paid < 1
                ? paid == 0 ? " e progresso na areia não pago" : $" e progresso na areia pago a {paid.ToString("P0", Pt)}"
                : "") +
            (meta.ResumedFrom is null ? " · do zero" :
                $" · continuando o modelo anterior; gráficos incluem {earlierRuns} treinos anteriores ({historyCount.ToString("N0", Pt)} episódios)");
        if (historyCount > 0)
        {
            RebuildEpisodeSeries();
        }
        var refs = new List<ChartReference>();
        if (meta?.Baselines.TryGetValue("accelerate", out var acc) == true)
        {
            refs.Add(new ChartReference(acc, $"só acelera: {acc.ToString("0.#", Pt)}"));
        }
        if (meta?.Baselines.TryGetValue("random", out var rnd) == true)
        {
            refs.Add(new ChartReference(rnd, $"aleatório: {rnd.ToString("0.#", Pt)}"));
        }
        BaselineRefs = refs;
    }

    /// <summary>Segue o "continuando de" de run em run e põe os episódios antigos antes; devolve quantos runs entraram.</summary>
    private int LoadHistory(RunMeta? current)
    {
        var home = RunFiles.DataHome();
        var chain = new List<string>();
        var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        for (var run = current; run?.ResumedFrom is { } model && chain.Count < 20;)
        {
            var dir = RunFiles.SourceRunDir(home, model, run.Started);
            if (dir is null || !seen.Add(dir))
            {
                break;
            }
            chain.Add(dir);
            run = RunFiles.ReadJson<RunMeta>(Path.Combine(dir, "meta.json"));
        }
        var loaded = 0;
        foreach (var dir in Enumerable.Reverse(chain))
        {
            var old = new JsonlTail<EpisodeRecord>(Path.Combine(dir, "episodes.jsonl")).ReadNew();
            if (old.Count > 0)
            {
                episodes.AddRange(old);
                loaded++;
            }
        }
        return loaded;
    }

    private void RebuildEpisodeSeries()
    {
        CheckpointSeries = episodes.Select(e => e.Checkpoints).ToList();
        CheckpointSmoothed = Smooth(CheckpointSeries);
        RewardSeries = episodes.Select(e => e.Reward).ToList();
        RewardSmoothed = Smooth(RewardSeries);
        var recent = episodes.TakeLast(SmoothWindow).ToList();
        EpisodesText = episodes.Count.ToString("N0", Pt);
        EpisodesDetail = historyCount == 0 ? "" : $"{(episodes.Count - historyCount).ToString("N0", Pt)} neste treino";
        var perLap = meta?.CheckpointsPerLap ?? 30;
        var best = episodes.MaxBy(e => e.Checkpoints)!;
        BestText = $"{best.Laps} voltas completas · {(best.Checkpoints / perLap).ToString("0.0", Pt)} voltas de pista percorridas";
        RecentText = $"{(recent.Average(e => e.Checkpoints) / perLap).ToString("0.0", Pt)} voltas de pista por episódio nos últimos {recent.Count}";
        var measured = episodes.Where(e => e.OffroadFraction is not null).ToList();
        OffroadSeries = measured.Select(e => e.OffroadFraction!.Value * 100).ToList();
        OffroadSmoothed = Smooth(OffroadSeries);
        var recentMeasured = measured.TakeLast(SmoothWindow).ToList();
        OffroadText = recentMeasured.Count == 0 ? "" :
            $"{recentMeasured.Average(e => e.OffroadFraction!.Value).ToString("P0", Pt)} do tempo na areia nos últimos {recentMeasured.Count} episódios";
    }

    private static List<double> Smooth(IReadOnlyList<double> s)
    {
        var outList = new List<double>(s.Count);
        double sum = 0;
        for (var i = 0; i < s.Count; i++)
        {
            sum += s[i];
            if (i >= SmoothWindow)
            {
                sum -= s[i - SmoothWindow];
            }
            outList.Add(sum / Math.Min(i + 1, SmoothWindow));
        }
        return outList;
    }

    private void ReadLive()
    {
        var path = Path.Combine(RunDir!, "live.json");
        if (!File.Exists(path))
        {
            IsRunning = false;
            return;
        }
        var stamp = File.GetLastWriteTimeUtc(path);
        var end = RunFiles.ReadJson<RunEnd>(Path.Combine(RunDir!, "report.json"));
        IsRunning = DateTime.UtcNow - stamp < TimeSpan.FromSeconds(10) && end is null;
        EndText = end switch
        {
            null => "",
            { Error: { Length: > 0 } err } => $"Terminou por erro aos {end.Minutes.ToString("0.#", Pt)} min (modelo salvo): {err}",
            { StoppedByUser: true } => $"Parado por você aos {end.Minutes.ToString("0.#", Pt)} min; modelo salvo.",
            _ => $"Terminou o orçamento ({end.Minutes.ToString("0.#", Pt)} min); modelo salvo.",
        };
        if (stamp == liveStamp)
        {
            return;
        }
        liveStamp = stamp;
        if (RunFiles.ReadJson<LiveTraining>(path) is not { } live)
        {
            return;
        }
        IsStarting = false;
        Decision.Update(live.Decision, DecisionViewModel.Decode(live.NetPng), meta?.CheckpointsPerLap ?? 30);
        TimestepsText = $"{live.Timesteps.ToString("N0", Pt)} passos · {live.StepsPerSecond.ToString("0", Pt)} passos/s";
    }

    [RelayCommand]
    private void Start()
    {
        if (!CanStart || !engine.IsReady)
        {
            Error = engine.Problem;
            return;
        }
        Error = null;
        var args = new List<string> { "smk", "train", "--minutes", SelectedMinutes.ToString(CultureInfo.InvariantCulture) };
        if (ResumeFromLatest && File.Exists(RunFiles.ChampionModel(dataHome)))
        {
            args.AddRange(["--resume", "champion"]);
        }
        else if (ResumeFromLatest && RunFiles.LatestModel(dataHome) is { } model)
        {
            args.AddRange(["--resume", model]);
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
        if (RunDir is null)
        {
            return;
        }
        File.WriteAllText(Path.Combine(RunDir, "stop"), "pedido pelo app");
    }

    public void Dispose() => timer.Stop();
}
