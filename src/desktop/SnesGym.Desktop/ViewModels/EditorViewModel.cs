using System.Collections.ObjectModel;
using System.Globalization;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;
using Avalonia.Threading;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using SnesGym.Desktop.Engine;

namespace SnesGym.Desktop.ViewModels;

/// <summary>
/// Tudo que define o jogo para a IA. Salvar troca o game.json de forma atômica: um treino rodando aplica recompensas no
/// passo seguinte e o resto no próximo episódio; a prévia relê sozinha.
/// </summary>
public sealed partial class EditorViewModel(EngineInfo engine) : ObservableObject, IAsyncDisposable
{
    private static readonly CultureInfo Pt = CultureInfo.GetCultureInfo("pt-BR");
    private static readonly Regex StateName = new("^[A-Za-z0-9_.-]{1,74}$", RegexOptions.Compiled);

    private GameDocument? doc;
    private WorkerSession? preview;

    public string[] MemoryKinds => GameDocument.MemoryKinds;
    public string[] TermKinds => GameDocument.TermKinds;
    public string[] Outcomes => GameDocument.Outcomes;
    public string[] Clips => RewardItem.Clips;

    public ObservableCollection<ActionItem> Actions { get; } = [];
    public ObservableCollection<SignalItem> Signals { get; } = [];
    public ObservableCollection<RewardItem> Rewards { get; } = [];
    public ObservableCollection<EndRuleItem> EndRules { get; } = [];
    public ObservableCollection<StartStateItem> StartStates { get; } = [];
    public LiveFrameViewModel Frame { get; } = new();

    [ObservableProperty] [NotifyPropertyChangedFor(nameof(HasGame))] private string gameId = "";
    [ObservableProperty] private string name = "";
    [ObservableProperty] private string rom = "";
    [ObservableProperty] private string notes = "";
    [ObservableProperty] private decimal speedPercent = 800;
    [ObservableProperty] private decimal actionRepeat = 4;
    [ObservableProperty] private decimal maxSteps = 3000;
    [ObservableProperty] private decimal liveMinProgress;

    [ObservableProperty] [NotifyPropertyChangedFor(nameof(ViewportRect))] private decimal viewLeft;
    [ObservableProperty] [NotifyPropertyChangedFor(nameof(ViewportRect))] private decimal viewTop;
    [ObservableProperty] [NotifyPropertyChangedFor(nameof(ViewportRect))] private decimal viewRight = 1;
    [ObservableProperty] [NotifyPropertyChangedFor(nameof(ViewportRect))] private decimal viewBottom = 1;
    [ObservableProperty] private decimal netWidth = 96;
    [ObservableProperty] private decimal netHeight = 72;
    [ObservableProperty] private bool grayscale = true;
    [ObservableProperty] private decimal stack = 4;

    [ObservableProperty] private string progressValue = "";
    [ObservableProperty] private string progressLabel = "";
    [ObservableProperty] private decimal? maxJump;
    [ObservableProperty] private string holdWhen = "";
    [ObservableProperty] private decimal stuckSteps;

    [ObservableProperty] private string newStateName = "";
    [ObservableProperty] [NotifyPropertyChangedFor(nameof(HasStatus))] private string? status;
    [ObservableProperty] [NotifyPropertyChangedFor(nameof(HasError))] private string? error;
    [ObservableProperty] [NotifyPropertyChangedFor(nameof(CanStartPreview))] private bool previewRunning;
    [ObservableProperty] private string previewText = "";
    [ObservableProperty] [NotifyPropertyChangedFor(nameof(HasSignalError))] private string? signalError;

    public bool HasGame => GameId.Length > 0;
    public bool HasStatus => Status is not null;
    public bool HasError => Error is not null;
    public bool HasSignalError => SignalError is not null;
    public bool CanStartPreview => !PreviewRunning && HasGame;

    public IReadOnlyList<double> ViewportRect => [(double)ViewLeft, (double)ViewTop, (double)ViewRight, (double)ViewBottom];

    public async Task OpenAsync(GameEntry? game)
    {
        await StopPreviewAsync();
        Status = null;
        Error = null;
        if (game is null)
        {
            doc = null;
            GameId = "";
            return;
        }
        try
        {
            Load(GameDocument.Load(game.Path));
        }
        catch (Exception ex) when (ex is IOException or JsonException or FormatException)
        {
            doc = null;
            GameId = "";
            Error = $"Não deu para abrir {game.Path}: {ex.Message}";
        }
    }

    private void Load(GameDocument document)
    {
        doc = document;
        var r = document.Root;
        GameId = document.Id;
        Name = GameDocument.Text(r, "name", document.Id);
        Rom = GameDocument.Text(r, "rom");
        Notes = GameDocument.Text(r, "notes");
        SpeedPercent = (decimal)GameDocument.Number(r, "speed_percent", 800);
        ActionRepeat = (decimal)GameDocument.Number(r, "action_repeat", 4);
        MaxSteps = (decimal)GameDocument.Number(r, "max_steps", 3000);
        LiveMinProgress = (decimal)GameDocument.Number(r["live"], "min_progress");
        var vp = r["viewport"] as JsonArray;
        decimal Corner(int i, decimal fallback) => vp is { Count: 4 } ? (decimal)GameDocument.AsNumber(vp[i], (double)fallback) : fallback;
        ViewLeft = Corner(0, 0);
        ViewTop = Corner(1, 0);
        ViewRight = Corner(2, 1);
        ViewBottom = Corner(3, 1);
        var per = r["perception"];
        NetWidth = (decimal)GameDocument.Number(per, "width", 96);
        NetHeight = (decimal)GameDocument.Number(per, "height", 72);
        Grayscale = GameDocument.Flag(per, "grayscale", true);
        Stack = (decimal)GameDocument.Number(per, "stack", 4);
        var pr = r["progress"];
        ProgressValue = GameDocument.Text(pr, "value");
        ProgressLabel = GameDocument.Text(pr, "label");
        MaxJump = pr is JsonObject p && p.ContainsKey("max_jump") ? (decimal)GameDocument.Number(pr, "max_jump") : null;
        HoldWhen = GameDocument.Text(pr, "hold_when");
        StuckSteps = (decimal)GameDocument.Number(pr, "stuck_steps", 0);

        Fill(Actions, r["actions"], o => new ActionItem(o));
        Fill(Signals, r["signals"], o => new SignalItem(o));
        Fill(Rewards, r["rewards"], o => new RewardItem(o));
        Fill(EndRules, r["end"], o => new EndRuleItem(o));
        LoadStates();
    }

    private static void Fill<T>(ObservableCollection<T> target, JsonNode? source, Func<JsonObject, T> make)
    {
        target.Clear();
        foreach (var item in (source as JsonArray ?? []).OfType<JsonObject>())
        {
            target.Add(make(item));
        }
    }

    private void LoadStates()
    {
        if (doc is null)
        {
            return;
        }
        var used = (doc.Root["start_states"] as JsonArray ?? []).Select(n => n?.GetValue<string>() ?? "").ToList();
        var files = doc.StateFiles().ToList();
        var keep = StartStates.Where(s => s.Used).Select(s => s.Name).ToHashSet();
        StartStates.Clear();
        foreach (var name in used.Concat(files).Distinct(StringComparer.OrdinalIgnoreCase))
        {
            StartStates.Add(new StartStateItem(name, used.Contains(name) || keep.Contains(name)));
        }
    }

    private JsonObject Build()
    {
        var r = (JsonObject)doc!.Root.DeepClone();
        GameDocument.SetText(r, "name", Name);
        GameDocument.SetText(r, "rom", Rom);
        GameDocument.SetText(r, "notes", Notes);
        GameDocument.SetNumber(r, "speed_percent", (double)SpeedPercent);
        GameDocument.SetNumber(r, "action_repeat", (double)ActionRepeat);
        GameDocument.SetNumber(r, "max_steps", (double)MaxSteps);
        var live = r["live"] as JsonObject ?? [];
        GameDocument.SetNumber(live, "min_progress", LiveMinProgress > 0 ? (double)LiveMinProgress : null);
        if (live.Count > 0)
        {
            r["live"] = live;
        }
        else
        {
            r.Remove("live");
        }
        r["viewport"] = new JsonArray((double)ViewLeft, (double)ViewTop, (double)ViewRight, (double)ViewBottom);
        var per = r["perception"] as JsonObject ?? [];
        GameDocument.SetNumber(per, "width", (double)NetWidth);
        GameDocument.SetNumber(per, "height", (double)NetHeight);
        per["grayscale"] = Grayscale;
        GameDocument.SetNumber(per, "stack", (double)Stack);
        r["perception"] = per.DeepClone();
        var pr = r["progress"] as JsonObject ?? [];
        GameDocument.SetText(pr, "value", ProgressValue);
        GameDocument.SetText(pr, "label", ProgressLabel);
        GameDocument.SetNumber(pr, "max_jump", MaxJump is null ? null : (double)MaxJump);
        GameDocument.SetText(pr, "hold_when", HoldWhen);
        GameDocument.SetNumber(pr, "stuck_steps", StuckSteps == 0 ? null : (double)StuckSteps);
        r["progress"] = pr.DeepClone();
        r["actions"] = new JsonArray(Actions.Select(a => (JsonNode)a.ToJson()).ToArray());
        r["signals"] = new JsonArray(Signals.Select(s => (JsonNode)s.ToJson()).ToArray());
        r["rewards"] = new JsonArray(Rewards.Select(t => (JsonNode)t.ToJson()).ToArray());
        r["end"] = new JsonArray(EndRules.Select(e => (JsonNode)e.ToJson()).ToArray());
        r["start_states"] = new JsonArray(StartStates.Where(s => s.Used).Select(s => (JsonNode)s.Name).ToArray());
        return r;
    }

    [RelayCommand]
    private async Task Save()
    {
        if (doc is null)
        {
            return;
        }
        var previous = doc.Root.DeepClone();
        try
        {
            Replace(doc.Root, Build());
            doc.Save();
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or InvalidOperationException)
        {
            Error = $"Não salvou: {ex.Message}";
            return;
        }
        await CheckAsync(previous);
    }

    /// <summary>Valida pelo motor; inválido volta o arquivo anterior para não quebrar um treino rodando.</summary>
    private async Task CheckAsync(JsonNode previous)
    {
        if (!engine.IsReady)
        {
            Status = $"Salvo às {DateTime.Now:HH:mm:ss} (motor indisponível para validar).";
            return;
        }
        try
        {
            var result = await EngineProcess.RunJsonAsync(engine, ["game", "check", GameId], CancellationToken.None);
            if (!result.Ok)
            {
                Replace(doc!.Root, (JsonObject)previous);
                doc.Save();
                Error = $"Inválido, nada mudou: {result.Reason()}";
                Status = null;
                return;
            }
            var summary = JsonSerializer.Deserialize<GameSummary>(result.Stdout);
            Error = summary is { Problems.Length: > 0 } ? "Salvo, mas falta para treinar: " + string.Join("; ", summary.Problems) : null;
            Status = $"Salvo às {DateTime.Now:HH:mm:ss}. Treino rodando aplica as recompensas no passo seguinte.";
        }
        catch (Exception ex) when (ex is JsonException or InvalidOperationException or IOException)
        {
            Error = $"Salvo, mas a validação falhou: {ex.Message}";
        }
    }

    private static void Replace(JsonObject target, JsonObject source)
    {
        target.Clear();
        foreach (var (key, value) in source)
        {
            target[key] = value?.DeepClone();
        }
    }

    [RelayCommand]
    private async Task Reload()
    {
        if (doc is not null)
        {
            await OpenAsync(new GameEntry(GameId, Name, doc.FilePath));
        }
    }

    [RelayCommand]
    private void AddAction() => Actions.Add(new ActionItem(new JsonObject { ["name"] = $"ação {Actions.Count + 1}" }));

    [RelayCommand]
    private void RemoveAction(ActionItem item) => Actions.Remove(item);

    [RelayCommand]
    private void AddSignal() => Signals.Add(new SignalItem(new JsonObject { ["name"] = $"sinal{Signals.Count + 1}", ["address"] = "0x0000" }));

    [RelayCommand]
    private void RemoveSignal(SignalItem item) => Signals.Remove(item);

    [RelayCommand]
    private void AddReward() => Rewards.Add(new RewardItem(new JsonObject { ["id"] = $"termo{Rewards.Count + 1}", ["kind"] = "step" }));

    [RelayCommand]
    private void RemoveReward(RewardItem item) => Rewards.Remove(item);

    [RelayCommand]
    private void AddEndRule() => EndRules.Add(new EndRuleItem(new JsonObject { ["when"] = "", ["outcome"] = "failed" }));

    [RelayCommand]
    private void RemoveEndRule(EndRuleItem item) => EndRules.Remove(item);

    [RelayCommand]
    private async Task StartPreview()
    {
        if (!CanStartPreview)
        {
            return;
        }
        Error = null;
        try
        {
            preview = WorkerSession.Start(engine, ["preview", GameId, "--player", "2"], OnPreviewAsync, OnPreviewFault);
            PreviewRunning = true;
            PreviewText = "Abrindo o EmuHawk…";
        }
        catch (Exception ex) when (ex is InvalidOperationException or System.ComponentModel.Win32Exception)
        {
            Error = $"A prévia não abriu: {ex.Message}";
        }
        await Task.CompletedTask;
    }

    [RelayCommand]
    private Task StopPreview() => StopPreviewAsync();

    private async Task StopPreviewAsync()
    {
        var session = preview;
        preview = null;
        if (session is not null)
        {
            await session.DisposeAsync();
        }
        PreviewRunning = false;
        Frame.Clear();
        PreviewText = "";
        foreach (var s in Signals)
        {
            s.LiveValue = "–";
        }
    }

    [RelayCommand]
    private async Task SaveState()
    {
        var name = NewStateName.Trim();
        if (name.EndsWith(".State", StringComparison.OrdinalIgnoreCase))
        {
            name = name[..^6];
        }
        if (!StateName.IsMatch(name))
        {
            Error = "Nome de largada: letras, números, ponto, hífen ou sublinhado, sem espaço.";
            return;
        }
        if (preview is null)
        {
            Error = "Abra a prévia, leve o jogo até a largada e salve.";
            return;
        }
        await preview.SendAsync($"save {name}.State");
    }

    [RelayCommand]
    private async Task LoadState(StartStateItem item)
    {
        if (preview is not null)
        {
            await preview.SendAsync($"load {item.Name}");
        }
    }

    private Task OnPreviewAsync(WorkerMessage m) => Dispatcher.UIThread.InvokeAsync(() => Apply(m)).GetTask();

    internal void Apply(WorkerMessage m)
    {
        switch (m.Type)
        {
            case "frame":
                Frame.Update(m.RawPng, m.NetPng, m.Viewport);
                PreviewText = $"Quadro {m.EmuFrame.ToString("N0", Pt)}, ida e volta p50 {m.RttP50.ToString("0.0", Pt)} ms";
                SignalError = m.SignalError;
                foreach (var s in Signals)
                {
                    s.LiveValue = m.Signals is { } values && values.TryGetValue(s.Name.Trim(), out var v) ? v.ToString("0.###", Pt) : "–";
                }
                break;
            case "notice" when m.Ok:
                Status = m.Action == "save" ? $"Largada {m.Name} salva. Marque-a para usar no treino." : $"Largada {m.Name} carregada.";
                if (m.Action == "save" && m.Name is { } saved)
                {
                    LoadStates();
                    if (StartStates.FirstOrDefault(s => s.Name == saved) is { } item)
                    {
                        item.Used = true;
                    }
                    NewStateName = "";
                }
                break;
            case "notice":
            case "error":
                Error = m.Message;
                break;
            case "stopped":
                PreviewRunning = false;
                break;
        }
    }

    private void OnPreviewFault(string message) => Dispatcher.UIThread.Post(() =>
    {
        Error = message;
        PreviewRunning = false;
    });

    public async ValueTask DisposeAsync() => await StopPreviewAsync();
}
