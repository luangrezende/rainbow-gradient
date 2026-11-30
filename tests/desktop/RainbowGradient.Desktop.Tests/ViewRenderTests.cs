using Avalonia;
using Avalonia.Controls;
using Avalonia.Headless;
using Avalonia.Logging;
using Avalonia.Markup.Xaml.Styling;
using Avalonia.Styling;
using Avalonia.Themes.Fluent;
using Avalonia.Threading;
using RainbowGradient.Desktop.Engine;
using RainbowGradient.Desktop.ViewModels;
using RainbowGradient.Desktop.Views;

namespace RainbowGradient.Desktop.Tests;

// Renderiza as telas reais com os estilos reais (Skia, sem janela) e salva PNG em bin/.../renders para olhar.
public sealed class ViewRenderTests
{
    private static readonly HeadlessUnitTestSession Session = HeadlessUnitTestSession.StartNew(typeof(RenderApp));

    private static Task OnUiThread(Func<Task> body) => Session.Dispatch(async () =>
    {
        await body();
        return true;
    }, CancellationToken.None);

    [Fact]
    public Task Overview_with_real_engine_doctor_renders_checks_and_pending_without_binding_errors() => OnUiThread(async () =>
    {
        var engine = EngineLocator.Find(AppContext.BaseDirectory);
        Assert.True(engine.IsReady, engine.Problem);
        var vm = new OverviewViewModel(engine);
        await vm.RefreshAsync();

        var errors = Render(new OverviewView { DataContext = vm }, "overview.png");

        Assert.Empty(errors);
        Assert.Null(vm.Error);
        Assert.Contains(vm.Checks, c => c.Label == "EmuHawk");
    });

    [Fact]
    public Task Overview_without_engine_shows_error_state() => OnUiThread(async () =>
    {
        var vm = new OverviewViewModel(new EngineInfo(null, null, "Repositório não encontrado."));
        await vm.RefreshAsync();

        var errors = Render(new OverviewView { DataContext = vm }, "overview-error.png");

        Assert.Empty(errors);
        Assert.True(vm.HasError);
        Assert.False(vm.HasChecks);
    });

    [Fact]
    public Task Main_window_and_idle_vision_render_without_binding_errors() => OnUiThread(() =>
    {
        var vm = new MainViewModel(new EngineInfo(null, null, "sem motor"));
        vm.SelectedNav = vm.NavItems[1];
        var sink = new BindingErrorSink();
        Logger.Sink = sink;
        var window = new MainWindow { DataContext = vm, Width = 1240, Height = 800 };
        window.Show();
        Dispatcher.UIThread.RunJobs();
        Save(window, "vision-idle.png");
        window.Close();

        Assert.Empty(sink.Errors);
        Assert.True(vm.Vision.CanStart);
        Assert.True(vm.Vision.ShowEmpty);
        return Task.CompletedTask;
    });

    [Fact]
    public Task Training_view_with_telemetry_renders_decision_and_curves_without_binding_errors() => OnUiThread(() =>
    {
        var home = Directory.CreateTempSubdirectory("rg-train").FullName;
        try
        {
            TelemetryFixture.Write(home, episodes: 60);
            var vm = new TrainingViewModel(new EngineInfo(null, null, "sem motor"), home, autoRefresh: false);

            var errors = Render(new TrainingView { DataContext = vm }, "training.png", height: 1500);

            Assert.Empty(errors);
            Assert.True(vm.HasRun);
            Assert.Equal(60, vm.CheckpointSeries.Count);
            Assert.Equal(60, vm.OffroadSeries.Count);
            Assert.Equal(60.0, vm.OffroadSeries[0]);
            Assert.True(vm.HasOffroad);
            Assert.True(vm.Decision.HasData);
            Assert.Equal(9, vm.Decision.Probabilities.Count);
            Assert.Contains(vm.Decision.Buttons, b => b.Label == "B" && b.IsOn);
            Assert.Contains(vm.Decision.StepTerms, t => t.IsPenalty);
        }
        finally
        {
            Directory.Delete(home, recursive: true);
        }
        return Task.CompletedTask;
    });

    [Fact]
    public Task Training_charts_include_episodes_of_runs_it_continued_from() => OnUiThread(() =>
    {
        var home = Directory.CreateTempSubdirectory("rg-chain").FullName;
        try
        {
            var first = TelemetryFixture.Write(home, episodes: 30, name: "smk-ppo-a");
            File.SetLastWriteTimeUtc(Path.Combine(first, "meta.json"), DateTime.UtcNow.AddHours(-1));
            TelemetryFixture.Write(home, episodes: 5, name: "smk-ppo-b", resumedFrom: Path.Combine(first, "model.zip"));
            var vm = new TrainingViewModel(new EngineInfo(null, null, "sem motor"), home, autoRefresh: false);

            Assert.EndsWith("smk-ppo-b", vm.RunDir);
            Assert.Equal(35, vm.CheckpointSeries.Count);
            Assert.Equal("35", vm.EpisodesText);
            Assert.Equal("5 neste treino", vm.EpisodesDetail);
            Assert.Contains("1 treinos anteriores", vm.RunDetail);
            Assert.Contains("areia -0,30 por passo e progresso na areia não pago", vm.RunDetail);
        }
        finally
        {
            Directory.Delete(home, recursive: true);
        }
        return Task.CompletedTask;
    });

    private static List<string> Render(Control view, string fileName, double height = 760)
    {
        var sink = new BindingErrorSink();
        Logger.Sink = sink;
        var window = new Window { Width = 1180, Height = height, Content = view };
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
        System.Runtime.CompilerServices.RuntimeHelpers.RunClassConstructor(typeof(OverviewView).TypeHandle);
        Styles.Add(new FluentTheme());
        Styles.Add(new StyleInclude(new Uri("avares://RainbowGradient/")) { Source = new Uri("avares://RainbowGradient/Views/Styles.axaml") });
    }
}
