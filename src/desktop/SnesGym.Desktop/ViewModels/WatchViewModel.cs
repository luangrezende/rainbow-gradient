using System.Globalization;
using System.Text.Json;
using System.Text.Json.Nodes;
using Avalonia.Threading;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using SnesGym.Desktop.Engine;

namespace SnesGym.Desktop.ViewModels;

/// <summary>O Rival do jogo jogando sozinho (`watch`), ao vivo com o overlay do OBS (`live`) ou contra você no P1 (`play`).</summary>
public sealed partial class WatchViewModel(EngineInfo engine) : ObservableObject, IAsyncDisposable
{
    private static readonly CultureInfo Pt = CultureInfo.GetCultureInfo("pt-BR");

    private WorkerSession? session;
    private GameEntry? game;
    private Dictionary<string, string> termLabels = [];
    private string progressLabel = "";
    private string pendingText = "";

    public DecisionViewModel Decision { get; } = new();
    public LiveFrameViewModel Frame { get; } = new();

    [ObservableProperty] [NotifyPropertyChangedFor(nameof(CanStart), nameof(CanGoLive))] private bool isRunning;
    [ObservableProperty] [NotifyPropertyChangedFor(nameof(HasError))] private string? error;
    [ObservableProperty] private string statusText = "";
    [ObservableProperty] private string lastOutcome = "";
    [ObservableProperty] [NotifyPropertyChangedFor(nameof(CanStart), nameof(CanGoLive))] private bool hasChampion;
    [ObservableProperty] private bool hasVersus;
    [ObservableProperty] [NotifyPropertyChangedFor(nameof(CanGoLive))] private bool liveReady;
    [ObservableProperty] private string liveText = "";
    [ObservableProperty] [NotifyPropertyChangedFor(nameof(HasOverlay))] private string? overlayUrl;

    public bool HasError => Error is not null;
    public bool HasOverlay => OverlayUrl is not null;
    public bool CanStart => !IsRunning && HasChampion;
    public bool CanGoLive => CanStart && LiveReady;
    public string GameName => game?.Name ?? "";

    public async Task SetGameAsync(GameEntry? next)
    {
        await StopAsync();
        game = next;
        OnPropertyChanged(nameof(GameName));
        Error = null;
        LastOutcome = "";
        HasChampion = next is not null && File.Exists(Path.Combine(Path.GetDirectoryName(next.Path)!, "rival", "champion.zip"));
        HasVersus = false;
        LiveReady = false;
        LiveText = "";
        termLabels = [];
        if (next is null)
        {
            return;
        }
        try
        {
            var doc = GameDocument.Load(next.Path);
            HasVersus = doc.Root["versus"] is JsonObject;
            termLabels = (doc.Root["rewards"] as JsonArray ?? []).OfType<JsonObject>()
                .ToDictionary(o => GameDocument.Text(o, "id"), o => GameDocument.Text(o, "label", GameDocument.Text(o, "id")));
            progressLabel = GameDocument.Text(doc.Root["progress"], "label");
            var championPath = Path.Combine(Path.GetDirectoryName(next.Path)!, "rival", "champion.json");
            var champion = HasChampion && File.Exists(championPath) ? JsonNode.Parse(File.ReadAllText(championPath)) : null;
            (LiveReady, LiveText) = LiveReadiness(champion, GameDocument.Number(doc.Root["live"], "min_progress"), progressLabel);
        }
        catch (Exception ex) when (ex is IOException or JsonException or FormatException or ArgumentException)
        {
            Error = ex.Message;
        }
        StatusText = HasChampion ? "" : "Este jogo ainda não tem Rival: treine primeiro.";
    }

    [RelayCommand]
    private void Watch() => Start(["watch", game!.Id], "A IA está jogando.");

    [RelayCommand]
    private void GoLive() => Start(["live", game!.Id], "Ao vivo.");

    [RelayCommand]
    private void Play() => Start(["play", game!.Id], "Você no controle 1, o Rival no outro.");

    private void Start(List<string> args, string text)
    {
        if (!CanStart)
        {
            return;
        }
        Error = null;
        try
        {
            session = WorkerSession.Start(engine, args, m => Dispatcher.UIThread.InvokeAsync(() => Apply(m)).GetTask(), OnFault);
            IsRunning = true;
            StatusText = "Abrindo o EmuHawk…";
            pendingText = text;
        }
        catch (Exception ex) when (ex is InvalidOperationException or System.ComponentModel.Win32Exception)
        {
            Error = $"Não abriu: {ex.Message}";
        }
    }

    internal void Apply(WorkerMessage m)
    {
        switch (m.Type)
        {
            case "hello":
                if (m.Mode == "policy" && m.Model is { } model)
                {
                    pendingText = $"A IA está jogando com {ModelLabel(model, game?.Id ?? "")}.";
                }
                StatusText = pendingText;
                OverlayUrl = m.Url;
                break;
            case "notice" when m.Action == "model" && m.Model is { } next:
                pendingText = $"A IA está jogando com {ModelLabel(next, game?.Id ?? "")}.";
                StatusText = pendingText;
                break;
            case "notice" when m.Action == "rival":
                StatusText = "Um Rival novo entrou na live.";
                break;
            case "frame":
                Frame.Update(m.RawPng, m.NetPng, m.Viewport);
                if (m.Policy is { } policy)
                {
                    Decision.Update(policy, termLabels, progressLabel);
                }
                if (m.Done)
                {
                    LastOutcome = $"Último episódio: {m.Outcome} com {Decision.ProgressText}";
                }
                StatusText = $"{pendingText} Ida e volta p50 {m.RttP50.ToString("0.0", Pt)} ms.";
                break;
            case "error":
                Error = m.Message;
                break;
            case "stopped":
                IsRunning = false;
                break;
        }
    }

    private void OnFault(string message) => Dispatcher.UIThread.Post(() =>
    {
        Error = message;
        IsRunning = false;
    });

    [RelayCommand]
    private Task Stop() => StopAsync();

    public async Task StopAsync()
    {
        var s = session;
        session = null;
        if (s is not null)
        {
            await s.DisposeAsync();
        }
        IsRunning = false;
        OverlayUrl = null;
        Frame.Clear();
    }

    /// <summary>Mesma regra do motor: a live abre quando o Rival termina a largada ou alcança o mínimo do jogo.</summary>
    internal static string ModelLabel(string path, string gameId)
    {
        var name = Path.GetFileNameWithoutExtension(path);
        var folder = Path.GetFileName(Path.GetDirectoryName(path));
        var parts = name.Split('_');
        if (folder != "checkpoints" || parts.Length != 3 || !long.TryParse(parts[1], out var steps))
        {
            return "o Rival";
        }
        var run = Path.GetFileName(Path.GetDirectoryName(Path.GetDirectoryName(path))) ?? "";
        var tag = run.StartsWith(gameId + "-", StringComparison.Ordinal) ? run[(gameId.Length + 1)..] : run;
        return $"o treino {tag} em {steps.ToString("N0", Pt)} passos";
    }

    internal static (bool Ready, string Text) LiveReadiness(JsonNode? champion, double minimum, string label)
    {
        if (champion is null)
        {
            return (false, "A live abre quando houver um Rival treinado.");
        }
        var metrics = champion["metrics"];
        var finished = GameDocument.Flag(metrics, "finished");
        var progress = GameDocument.Number(metrics, "progress");
        var version = GameDocument.Number(champion, "version");
        var unit = label.Length > 0 ? $" {label}" : "";
        var levels = GameDocument.Number(metrics, "levels");
        if (levels > 0)
        {
            return (true, string.Create(Pt, $"Pronto para a live: o Rival v{version:0} passa {levels:0} {(levels == 1 ? "fase" : "fases")}."));
        }
        if (finished)
        {
            return (true, $"Pronto para a live: o Rival v{version:0} termina a largada.");
        }
        return progress >= minimum
            ? (true, string.Create(Pt, $"Pronto para a live: o Rival v{version:0} chega a {progress:N0}{unit}."))
            : (false, string.Create(Pt, $"A live abre quando o Rival chegar a {minimum:N0}{unit}; hoje o v{version:0} chega a {progress:N0}."));
    }

    public async ValueTask DisposeAsync() => await StopAsync();
}

public sealed partial class EnvironmentViewModel(EngineInfo engine) : ObservableObject
{
    public System.Collections.ObjectModel.ObservableCollection<DoctorCheck> Checks { get; } = [];

    [ObservableProperty] private string emuHawkPath = "";
    [ObservableProperty] private bool isBusy;
    [ObservableProperty] [NotifyPropertyChangedFor(nameof(HasError))] private string? error;
    [ObservableProperty] private string status = "";

    public bool HasError => Error is not null;
    public string RepoText => engine.RepoRoot ?? "–";

    [RelayCommand]
    public async Task RefreshAsync()
    {
        if (!engine.IsReady)
        {
            Error = engine.Problem;
            return;
        }
        IsBusy = true;
        try
        {
            var result = await EngineProcess.RunJsonAsync(engine, ["doctor"], CancellationToken.None);
            if (result.ExitCode is not (0 or CliResult.Blocked))
            {
                Error = result.Reason();
                return;
            }
            Checks.Clear();
            foreach (var c in DoctorReport.Parse(result.Stdout))
            {
                Checks.Add(c);
            }
            Error = null;
        }
        catch (Exception ex) when (ex is JsonException or InvalidOperationException or System.ComponentModel.Win32Exception)
        {
            Error = $"O diagnóstico falhou: {ex.Message}";
        }
        finally
        {
            IsBusy = false;
        }
    }

    [RelayCommand]
    private async Task SetEmuHawk()
    {
        if (EmuHawkPath.Trim().Length == 0)
        {
            Error = "Escolha o EmuHawk.exe.";
            return;
        }
        var result = await EngineProcess.RunJsonAsync(engine, ["config", "set", "--emuhawk", EmuHawkPath.Trim()], CancellationToken.None);
        if (!result.Ok)
        {
            Error = result.Reason();
            return;
        }
        Status = "EmuHawk configurado.";
        EmuHawkPath = "";
        await RefreshAsync();
    }
}
