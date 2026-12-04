using System.Collections.ObjectModel;
using Avalonia.Controls;
using Avalonia.Media;
using CommunityToolkit.Mvvm.ComponentModel;
using SnesGym.Desktop.Engine;

namespace SnesGym.Desktop.ViewModels;

public sealed record NavItem(string Title, Geometry Icon, ObservableObject Page)
{
    // O ListBoxItem expõe ToString() como nome de acessibilidade; sem isto o leitor de tela lê o record inteiro.
    public override string ToString() => Title;
}

public sealed partial class MainViewModel : ObservableObject, IAsyncDisposable
{
    private readonly string dataHome;

    public MainViewModel(EngineInfo engine, string? dataHome = null, bool autoRefresh = true)
    {
        this.dataHome = dataHome ?? EngineLocator.DataHome();
        Games = new GamesViewModel(engine, id => SelectGame(id, openEditor: true));
        Editor = new EditorViewModel(engine);
        Training = new TrainingViewModel(engine, this.dataHome, autoRefresh);
        Watch = new WatchViewModel(engine);
        Environment = new EnvironmentViewModel(engine);
        NavItems =
        [
            new NavItem("Jogos", Icon("GamesIcon"), Games),
            new NavItem("Configurar", Icon("TuneIcon"), Editor),
            new NavItem("Treino", Icon("ChartIcon"), Training),
            new NavItem("Assistir", Icon("EyeIcon"), Watch),
            new NavItem("Ambiente", Icon("HomeIcon"), Environment),
        ];
        selectedNav = NavItems[0];
        ReloadGames();
    }

    public static string Version => "v" + typeof(MainViewModel).Assembly.GetName().Version?.ToString(3);

    public GamesViewModel Games { get; }
    public EditorViewModel Editor { get; }
    public TrainingViewModel Training { get; }
    public WatchViewModel Watch { get; }
    public EnvironmentViewModel Environment { get; }
    public IReadOnlyList<NavItem> NavItems { get; }
    public ObservableCollection<GameEntry> GameList { get; } = [];

    [ObservableProperty] private NavItem selectedNav;
    [ObservableProperty] private GameEntry? currentGame;

    public ObservableObject CurrentPage => SelectedNav.Page;

    partial void OnSelectedNavChanged(NavItem value) => OnPropertyChanged(nameof(CurrentPage));

    partial void OnCurrentGameChanged(GameEntry? value)
    {
        _ = Editor.OpenAsync(value);
        Training.SetGame(value);
        _ = Watch.SetGameAsync(value);
    }

    public void ReloadGames()
    {
        var keep = CurrentGame?.Id;
        GameList.Clear();
        foreach (var g in GameDocument.List(dataHome))
        {
            GameList.Add(g);
        }
        CurrentGame = GameList.FirstOrDefault(g => g.Id == keep) ?? GameList.FirstOrDefault();
    }

    private void SelectGame(string id, bool openEditor)
    {
        ReloadGames();
        CurrentGame = GameList.FirstOrDefault(g => g.Id == id) ?? CurrentGame;
        if (openEditor)
        {
            SelectedNav = NavItems[1];
        }
    }

    public async Task StartAsync()
    {
        await Games.RefreshAsync();
        await Environment.RefreshAsync();
    }

    private static Geometry Icon(string key) =>
        Avalonia.Application.Current?.TryFindResource(key, out var g) == true && g is Geometry geometry
            ? geometry
            : new StreamGeometry();

    public async ValueTask DisposeAsync()
    {
        Training.Dispose();
        await Editor.DisposeAsync();
        await Watch.DisposeAsync();
    }
}
