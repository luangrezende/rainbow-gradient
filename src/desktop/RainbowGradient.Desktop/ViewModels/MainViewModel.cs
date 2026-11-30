using Avalonia.Controls;
using Avalonia.Media;
using CommunityToolkit.Mvvm.ComponentModel;
using RainbowGradient.Desktop.Engine;

namespace RainbowGradient.Desktop.ViewModels;

public sealed record NavItem(string Title, Geometry Icon, ObservableObject Page)
{
    // O ListBoxItem expõe ToString() como nome de acessibilidade; sem isto o leitor de tela lê o record inteiro.
    public override string ToString() => Title;
}

public sealed partial class MainViewModel : ObservableObject, IAsyncDisposable
{
    public static string Version => "v" + typeof(MainViewModel).Assembly.GetName().Version?.ToString(3);

    public MainViewModel(EngineInfo engine)
    {
        Overview = new OverviewViewModel(engine);
        Vision = new VisionViewModel(engine);
        Training = new TrainingViewModel(engine);
        NavItems =
        [
            new NavItem("Overview", Icon("HomeIcon"), Overview),
            new NavItem("Treino", Icon("ChartIcon"), Training),
            new NavItem("Visão e decisões", Icon("EyeIcon"), Vision),
        ];
        selectedNav = NavItems[0];
        Overview.OpenVision = () => SelectedNav = NavItems[2];
    }

    public OverviewViewModel Overview { get; }
    public VisionViewModel Vision { get; }
    public TrainingViewModel Training { get; }
    public IReadOnlyList<NavItem> NavItems { get; }

    [ObservableProperty]
    private NavItem selectedNav;

    public ObservableObject CurrentPage => SelectedNav.Page;

    partial void OnSelectedNavChanged(NavItem value) => OnPropertyChanged(nameof(CurrentPage));

    private static Geometry Icon(string key) =>
        Avalonia.Application.Current?.TryFindResource(key, out var g) == true && g is Geometry geometry
            ? geometry
            : new StreamGeometry();

    public async ValueTask DisposeAsync()
    {
        Training.Dispose();
        await Vision.StopAsync();
    }
}
