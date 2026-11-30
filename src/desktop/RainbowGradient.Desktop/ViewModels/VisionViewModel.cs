using System.Globalization;
using Avalonia.Media.Imaging;
using Avalonia.Threading;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using RainbowGradient.Desktop.Engine;

namespace RainbowGradient.Desktop.ViewModels;

public enum VisionState
{
    Idle,
    Starting,
    Running,
    Stopping,
    Failed,
}

public sealed partial class VisionViewModel(EngineInfo engine) : ObservableObject
{
    private PreviewSession? session;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(IsIdle), nameof(IsStarting), nameof(IsRunning), nameof(IsFailed), nameof(StatusText),
        nameof(CanStart), nameof(CanStop), nameof(ShowEmpty))]
    private VisionState state = VisionState.Idle;

    [ObservableProperty]
    private Bitmap? rawFrame;

    [ObservableProperty]
    private Bitmap? netFrame;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(IsNullEmulator), nameof(IsVersus))]
    private string mode = "";

    [ObservableProperty]
    private string? error;

    [ObservableProperty]
    private string emuFrameText = "–";

    [ObservableProperty]
    private string latencyText = "–";

    [ObservableProperty]
    private string stepsText = "–";

    [ObservableProperty]
    private string rawSizeText = "–";

    [ObservableProperty]
    private string netShapeText = "–";

    public int Player { get; } = 2;

    public bool IsIdle => State == VisionState.Idle;
    public bool IsStarting => State == VisionState.Starting;
    public bool IsRunning => State == VisionState.Running;
    public bool IsFailed => State == VisionState.Failed;
    public bool IsNullEmulator => Mode == "null-emulator";
    public bool CanStart => State is VisionState.Idle or VisionState.Failed;
    public bool CanStop => State is VisionState.Starting or VisionState.Running;
    public bool ShowEmpty => State is VisionState.Idle or VisionState.Failed && RawFrame is null;

    public string StatusText => State switch
    {
        VisionState.Idle => "Parado",
        VisionState.Starting => "Abrindo o EmuHawk…",
        VisionState.Running => "Ao vivo",
        VisionState.Stopping => "Encerrando…",
        _ => "Falhou",
    };

    public DecisionViewModel Decision { get; } = new();

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(IsWatching))]
    private string? watchingModel;

    [ObservableProperty]
    private string outcomeText = "";

    public bool IsWatching => WatchingModel is not null;

    [RelayCommand]
    private void Start() => Launch(["preview", "--player", Player.ToString(CultureInfo.InvariantCulture), "--fps", "12"], null);

    [RelayCommand]
    private void WatchAi()
    {
        var model = RunFiles.LatestModel(RunFiles.DataHome());
        if (model is null)
        {
            Error = "Nenhum modelo treinado ainda. Treine na tela Treino primeiro.";
            State = VisionState.Failed;
            return;
        }
        Launch(["smk", "watch", "--model", model, "--fps", "12"], model);
    }

    [RelayCommand]
    private void PlayRival()
    {
        if (!File.Exists(RunFiles.ChampionModel(RunFiles.DataHome())))
        {
            Error = "Ainda não há Rival (campeão). Treine na tela Treino e promova um modelo.";
            State = VisionState.Failed;
            return;
        }
        Launch(["smk", "play", "--model", "champion", "--fps", "12"], RunFiles.ChampionModel(RunFiles.DataHome()));
    }

    public bool IsVersus => Mode == "versus";

    private void Launch(string[] workerArgs, string? model)
    {
        if (!CanStart)
        {
            return;
        }
        Error = null;
        OutcomeText = "";
        WatchingModel = model;
        if (!engine.IsReady)
        {
            Error = engine.Problem;
            State = VisionState.Failed;
            return;
        }
        State = VisionState.Starting;
        try
        {
            session = PreviewSession.Start(engine, workerArgs, OnMessageAsync, OnFault);
        }
        catch (Exception ex) when (ex is InvalidOperationException or System.ComponentModel.Win32Exception)
        {
            Error = ex.Message;
            State = VisionState.Failed;
        }
    }

    [RelayCommand]
    public async Task StopAsync()
    {
        if (session is null)
        {
            return;
        }
        var s = session;
        session = null;
        if (State != VisionState.Failed)
        {
            State = VisionState.Stopping;
        }
        await s.DisposeAsync();
        if (State != VisionState.Failed)
        {
            State = VisionState.Idle;
        }
    }

    private Task OnMessageAsync(PreviewMessage msg)
    {
        Bitmap? raw = null;
        Bitmap? net = null;
        Bitmap? decisionNet = null;
        if (msg.Type == "frame")
        {
            raw = Decode(msg.RawPng);
            net = Decode(msg.NetPng);
            decisionNet = msg.Policy is null ? null : Decode(msg.NetPng);
        }
        Dispatcher.UIThread.Post(() =>
        {
            Apply(msg, raw, net);
            if (msg.Policy is { } policy)
            {
                Decision.Update(policy, decisionNet);
                if (msg.Done)
                {
                    OutcomeText = $"Fim do episódio {policy.Episode}: {policy.Checkpoints:0.#} checkpoints, {policy.Laps} voltas ({msg.Outcome}). Recomeçando.";
                }
            }
        });
        return Task.CompletedTask;
    }

    private void Apply(PreviewMessage msg, Bitmap? raw, Bitmap? net)
    {
        switch (msg.Type)
        {
            case "status" or "hello":
                Mode = msg.Mode ?? Mode;
                break;
            case "frame":
                Mode = msg.Mode ?? Mode;
                var oldRaw = RawFrame;
                var oldNet = NetFrame;
                RawFrame = raw;
                NetFrame = net;
                oldRaw?.Dispose();
                oldNet?.Dispose();
                var ci = CultureInfo.GetCultureInfo("pt-BR");
                EmuFrameText = msg.EmuFrame.ToString("N0", ci) + (msg.Lagged ? " (lag)" : "");
                LatencyText = $"p50 {msg.RttP50.ToString("0.0", ci)} ms · p95 {msg.RttP95.ToString("0.0", ci)} ms";
                StepsText = msg.Steps.ToString("N0", ci);
                RawSizeText = msg.RawSize is [var w, var h] ? $"{w}×{h} RGB" : "–";
                NetShapeText = msg.NetShape is [var c, var nh, var nw] ? $"{c} quadros × {nw}×{nh} cinza" : "–";
                if (State == VisionState.Starting)
                {
                    State = VisionState.Running;
                }
                OnPropertyChanged(nameof(ShowEmpty));
                break;
            case "error":
                Error = msg.Message;
                State = VisionState.Failed;
                break;
        }
    }

    private void OnFault(string message) => Dispatcher.UIThread.Post(() =>
    {
        Error = message;
        State = VisionState.Failed;
    });

    private static Bitmap? Decode(string? base64)
    {
        if (string.IsNullOrEmpty(base64))
        {
            return null;
        }
        using var ms = new MemoryStream(Convert.FromBase64String(base64));
        return new Bitmap(ms);
    }
}
