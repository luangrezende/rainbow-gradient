using Avalonia;
using Avalonia.Controls;
using Avalonia.Headless;
using Avalonia.Logging;
using Avalonia.Markup.Xaml.Styling;
using Avalonia.Styling;
using Avalonia.Themes.Fluent;
using Avalonia.Threading;
using Avalonia.VisualTree;
using SnesGym.Desktop.Engine;
using SnesGym.Desktop.ViewModels;
using SnesGym.Desktop.Views;

namespace SnesGym.Desktop.Tests;

// Renderiza as telas reais com os estilos reais (Skia, sem janela) e salva PNG em bin/.../renders para olhar.
public sealed class ViewRenderTests
{
    private static readonly HeadlessUnitTestSession Session = HeadlessUnitTestSession.StartNew(typeof(RenderApp));
    private static readonly EngineInfo NoEngine = EngineInfo.Missing("sem motor");

    private static Task OnUiThread(Func<Task> body) => Session.Dispatch(async () =>
    {
        await body();
        return true;
    }, CancellationToken.None);

    private static Task WithHome(Func<string, Task> body) => OnUiThread(async () =>
    {
        var home = Directory.CreateTempSubdirectory("sg-ui").FullName;
        try
        {
            await body(home);
        }
        finally
        {
            Directory.Delete(home, recursive: true);
        }
    });

    [Fact]
    public Task Every_page_of_the_main_window_renders_without_binding_errors() => WithHome(async home =>
    {
        TelemetryFixture.WriteGame(home);
        TelemetryFixture.WriteRun(home, episodes: 30);
        var vm = new MainViewModel(NoEngine, home, autoRefresh: false);
        await using var _ = vm;
        Assert.Equal("demo", vm.CurrentGame?.Id);

        foreach (var nav in vm.NavItems)
        {
            vm.SelectedNav = nav;
            var errors = RenderWindow(vm, $"page-{nav.Title.ToLowerInvariant()}.png");
            Assert.True(errors.Count == 0, nav.Title + ": " + string.Join("; ", errors));
        }
    });

    [Fact]
    public Task Training_shows_live_decision_curves_and_applied_reward_revision() => WithHome(home =>
    {
        var gamePath = TelemetryFixture.WriteGame(home);
        TelemetryFixture.WriteRun(home, episodes: 60);
        var vm = new TrainingViewModel(NoEngine, home, autoRefresh: false);
        vm.SetGame(new GameEntry("demo", "Jogo Demo", gamePath));

        var errors = Render(new TrainingView { DataContext = vm }, "training.png", height: 1500);

        Assert.Empty(errors);
        Assert.Equal(60, vm.ProgressSeries.Count);
        Assert.Equal("correr", vm.Decision.ActionLabel);
        Assert.Equal("Right + Y", vm.Decision.ButtonsText);
        Assert.Contains(vm.Decision.Signals, s => s.Name == "lives" && s.Value == "5");
        Assert.True(vm.Frame.HasFrame);
        Assert.Equal(4, vm.Tuning.Count);
        Assert.Contains(vm.TermAverages, t => t.Name == "Morte" && t.IsPenalty);
        Assert.Contains("Revisão 1", vm.TuningText);
        Assert.Equal("14 falharam, 6 terminaram", vm.OutcomesText);
        return Task.CompletedTask;
    });

    [Fact]
    public Task Training_reward_tuning_changes_only_weight_and_enabled_in_the_game_file() => WithHome(home =>
    {
        var gamePath = TelemetryFixture.WriteGame(home);
        var vm = new TrainingViewModel(NoEngine, home, autoRefresh: false);
        vm.SetGame(new GameEntry("demo", "Jogo Demo", gamePath));

        vm.Tuning.Single(t => t.Id == "bananas").Weight = 0.7m;
        vm.Tuning.Single(t => t.Id == "stall").Enabled = true;
        vm.ApplyTuning();

        var rewards = GameDocument.Load(gamePath).Root["rewards"]!.AsArray();
        var bananas = rewards.Single(r => GameDocument.Text(r, "id") == "bananas");
        Assert.Equal(0.7, GameDocument.Number(bananas, "weight"));
        Assert.Equal("gain", GameDocument.Text(bananas, "clip"));
        Assert.True(GameDocument.Flag(rewards.Single(r => GameDocument.Text(r, "id") == "stall"), "enabled", true));
        Assert.Equal("abc123", GameDocument.Text(GameDocument.Load(gamePath).Root, "rom_sha1"));
        return Task.CompletedTask;
    });

    [Fact]
    public Task Editor_renders_every_tab_and_live_preview_values() => WithHome(async home =>
    {
        var gamePath = TelemetryFixture.WriteGame(home);
        var vm = new EditorViewModel(NoEngine);
        await vm.OpenAsync(new GameEntry("demo", "Jogo Demo", gamePath));
        vm.Apply(new WorkerMessage
        {
            Version = 2, Type = "frame", RawPng = TelemetryFixture.TinyPng, NetPng = TelemetryFixture.TinyPng,
            Viewport = [0, 0, 1, 0.5], Signals = new() { ["x"] = 121, ["lives"] = 5, ["half"] = 60.5 }, EmuFrame = 10,
        });

        var view = new EditorView { DataContext = vm };
        var window = new Window { Width = 1320, Height = 900, Content = view };
        var sink = new BindingErrorSink();
        Logger.Sink = sink;
        window.Show();
        var tabs = view.GetVisualDescendants().OfType<TabControl>().Single();
        for (var i = 0; i < tabs.ItemCount; i++)
        {
            tabs.SelectedIndex = i;
            Dispatcher.UIThread.RunJobs();
            Save(window, $"editor-{i}.png");
        }
        window.Close();

        Assert.Empty(sink.Errors);
        Assert.Equal(4, vm.Actions.Count);
        Assert.Equal("0x0575", vm.Signals[1].Address);
        Assert.Equal("60,5", vm.Signals[2].LiveValue);
        Assert.Equal(["largada.State", "outra.State"], vm.StartStates.Select(s => s.Name));
        Assert.True(vm.StartStates[0].Used);
        Assert.False(vm.StartStates[1].Used);
        Assert.Equal(0.5m, vm.ViewBottom);
    });

    [Fact]
    public Task Editor_save_writes_edits_and_keeps_unedited_fields() => WithHome(async home =>
    {
        var gamePath = TelemetryFixture.WriteGame(home);
        var vm = new EditorViewModel(NoEngine);
        await vm.OpenAsync(new GameEntry("demo", "Jogo Demo", gamePath));

        vm.Name = "Demo 2";
        vm.ViewBottom = 0.75m;
        vm.LiveMinProgress = 1500;
        vm.Rewards[0].Weight = 0.25m;
        vm.StartStates[1].Used = true;
        vm.RemoveActionCommand.Execute(vm.Actions[3]);
        await vm.SaveCommand.ExecuteAsync(null);

        var root = GameDocument.Load(gamePath).Root;
        Assert.Equal("Demo 2", GameDocument.Text(root, "name"));
        Assert.Equal("[0,0,1,0.75]", root["viewport"]!.ToJsonString());
        Assert.Equal(0.25, GameDocument.Number(root["rewards"]![0], "weight"));
        Assert.Equal(1500, GameDocument.Number(root["live"], "min_progress"));
        Assert.Equal(3, root["actions"]!.AsArray().Count);
        Assert.Equal("""["largada.State","outra.State"]""", root["start_states"]!.ToJsonString());
        Assert.Equal("abc123", GameDocument.Text(root, "rom_sha1"));
        Assert.Equal(3, GameDocument.Number(root["evaluation"], "episodes"));
        Assert.Equal("x / 2", GameDocument.Text(root["signals"]![2], "expr"));
        Assert.Equal(64, GameDocument.Number(root["progress"], "max_jump"));
        Assert.Contains("Salvo", vm.Status);
    });

    [Fact]
    public Task Watch_without_champion_explains_and_disables_start() => WithHome(async home =>
    {
        var gamePath = TelemetryFixture.WriteGame(home);
        var vm = new WatchViewModel(NoEngine);
        await vm.SetGameAsync(new GameEntry("demo", "Jogo Demo", gamePath));

        var errors = Render(new WatchView { DataContext = vm }, "watch-idle.png");

        Assert.Empty(errors);
        Assert.False(vm.CanStart);
        Assert.True(vm.HasVersus);
        Assert.Contains("ainda não tem Rival", vm.StatusText);
    });

    [Fact]
    public Task Watch_live_shows_the_overlay_address_for_obs() => WithHome(async home =>
    {
        var gamePath = TelemetryFixture.WriteGame(home);
        var rival = Path.Combine(Path.GetDirectoryName(gamePath)!, "rival");
        Directory.CreateDirectory(rival);
        File.WriteAllText(Path.Combine(rival, "champion.zip"), "modelo");
        File.WriteAllText(Path.Combine(rival, "champion.json"), """{"version":3,"metrics":{"finished":true,"progress":9}}""");
        var vm = new WatchViewModel(NoEngine);
        await vm.SetGameAsync(new GameEntry("demo", "Jogo Demo", gamePath));
        Assert.True(vm.CanGoLive);

        vm.Apply(new WorkerMessage { Version = 2, Type = "hello", Mode = "live", Url = "http://127.0.0.1:18765/" });
        var errors = Render(new WatchView { DataContext = vm }, "watch-live.png");

        Assert.Empty(errors);
        Assert.True(vm.HasOverlay);
        Assert.Equal("http://127.0.0.1:18765/", vm.OverlayUrl);
    });

    [Fact]
    public Task Real_engine_lists_games_and_runs_doctor() => WithHome(async home =>
    {
        var engine = EngineLocator.Find(AppContext.BaseDirectory);
        Assert.True(engine.IsReady, engine.Problem);
        TelemetryFixture.WriteGame(home);
        var previous = Environment.GetEnvironmentVariable(EngineLocator.HomeVariable);
        Environment.SetEnvironmentVariable(EngineLocator.HomeVariable, home);
        try
        {
            var games = new GamesViewModel(engine, _ => { });
            await games.RefreshAsync();
            var env = new EnvironmentViewModel(engine);
            await env.RefreshAsync();

            Assert.Null(games.Error);
            var demo = Assert.Single(games.Games);
            Assert.False(demo.Ready);
            Assert.True(demo.HasProblems);
            Assert.Contains(games.Presets, p => p.Name == "Super Mario Kart");
            Assert.Null(env.Error);
            Assert.Contains(env.Checks, c => c.Label == "EmuHawk");
            Assert.Empty(Render(new GamesView { DataContext = games }, "games-real.png"));
            Assert.Empty(Render(new EnvironmentView { DataContext = env }, "environment-real.png"));
        }
        finally
        {
            Environment.SetEnvironmentVariable(EngineLocator.HomeVariable, previous);
        }
    });

    [Fact]
    public Task Nav_item_exposes_only_its_title_as_accessible_name() => OnUiThread(() =>
    {
        var item = new NavItem("Treino", new Avalonia.Media.StreamGeometry(), new EnvironmentViewModel(NoEngine));

        Assert.Equal("Treino", item.ToString());
        return Task.CompletedTask;
    });

    private static List<string> RenderWindow(MainViewModel vm, string fileName)
    {
        var sink = new BindingErrorSink();
        Logger.Sink = sink;
        var window = new MainWindow { DataContext = vm, Width = 1320, Height = 900 };
        window.Show();
        Dispatcher.UIThread.RunJobs();
        Save(window, fileName);
        window.Close();
        return sink.Errors;
    }

    private static List<string> Render(Control view, string fileName, double height = 860)
    {
        var sink = new BindingErrorSink();
        Logger.Sink = sink;
        var window = new Window { Width = 1320, Height = height, Content = view };
        window.Show();
        Dispatcher.UIThread.RunJobs();
        Save(window, fileName);
        window.Close();
        return sink.Errors;
    }

    private static void Save(Window window, string fileName)
    {
        var folder = Path.Combine(AppContext.BaseDirectory, "renders");
        Directory.CreateDirectory(folder);
        window.CaptureRenderedFrame()?.Save(Path.Combine(folder, fileName), Avalonia.Media.Imaging.PngBitmapEncoderOptions.Default);
    }

    private sealed class BindingErrorSink : ILogSink
    {
        public List<string> Errors { get; } = [];

        public bool IsEnabled(LogEventLevel level, string area) => level >= LogEventLevel.Warning && area == LogArea.Binding;

        public void Log(LogEventLevel level, string area, object? source, string messageTemplate) => Errors.Add(messageTemplate);

        public void Log(LogEventLevel level, string area, object? source, string messageTemplate, params object?[] propertyValues) =>
            Errors.Add(messageTemplate + " " + string.Join(" | ", propertyValues));
    }
}

public sealed class RenderApp : Application
{
    public static AppBuilder BuildAvaloniaApp() => AppBuilder.Configure<RenderApp>()
        .UseSkia()
        .UseHeadless(new AvaloniaHeadlessPlatformOptions { UseHeadlessDrawing = false });

    public override void Initialize()
    {
        RequestedThemeVariant = ThemeVariant.Dark;
        System.Runtime.CompilerServices.RuntimeHelpers.RunClassConstructor(typeof(EditorView).TypeHandle);
        Styles.Add(new FluentTheme());
        Styles.Add(new StyleInclude(new Uri("avares://SnesGym/")) { Source = new Uri("avares://SnesGym/Views/Styles.axaml") });
    }
}
