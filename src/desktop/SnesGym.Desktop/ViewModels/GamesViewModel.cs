using System.Collections.ObjectModel;
using System.Globalization;
using System.Text.Json;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using SnesGym.Desktop.Engine;

namespace SnesGym.Desktop.ViewModels;

public sealed record GameRow(GameSummary Game)
{
    private static readonly CultureInfo Pt = CultureInfo.GetCultureInfo("pt-BR");

    public string Name => Game.Name;
    public string Id => Game.Id;
    public bool Ready => Game.Ready;
    public string Counts => $"{Count(Game.Actions, "ação", "ações")}, {Count(Game.Rewards, "recompensa", "recompensas")}, " +
        Count(Game.StartStates, "largada", "largadas");

    private static string Count(int n, string one, string many) => $"{n} {(n == 1 ? one : many)}";
    public string Problems => string.Join("\n", Game.Problems);
    public bool HasProblems => Game.Problems.Length > 0;

    public string ChampionText => Game.Champion switch
    {
        null => "sem Rival",
        { Finished: true } c => string.Create(Pt, $"Rival v{c.Version}: termina em {c.Seconds:0.0} s"),
        { } c => string.Create(Pt, $"Rival v{c.Version}: não termina ({c.Progress:0.#})"),
    };
}

public sealed record Preset(string Name, string Path)
{
    public override string ToString() => Name;
}

public sealed partial class GamesViewModel(EngineInfo engine, Action<string> onCreated) : ObservableObject
{
    public ObservableCollection<GameRow> Games { get; } = [];
    public ObservableCollection<Preset> Presets { get; } = [];

    [ObservableProperty] private string newName = "";
    [ObservableProperty] private string newRom = "";
    [ObservableProperty] private Preset? selectedPreset;
    [ObservableProperty] [NotifyPropertyChangedFor(nameof(CanAct))] private bool isBusy;
    [ObservableProperty] [NotifyPropertyChangedFor(nameof(HasError))] private string? error;

    public bool HasError => Error is not null;
    public bool CanAct => !IsBusy && engine.IsReady;

    [RelayCommand]
    public async Task RefreshAsync()
    {
        LoadPresets();
        if (!engine.IsReady)
        {
            Error = engine.Problem;
            return;
        }
        IsBusy = true;
        try
        {
            var result = await EngineProcess.RunJsonAsync(engine, ["game", "list"], CancellationToken.None);
            if (!result.Ok)
            {
                Error = result.Reason();
                return;
            }
            Games.Clear();
            foreach (var g in JsonSerializer.Deserialize<GameSummary[]>(result.Stdout) ?? [])
            {
                Games.Add(new GameRow(g));
            }
            Error = null;
        }
        catch (Exception ex) when (ex is JsonException or InvalidOperationException or System.ComponentModel.Win32Exception)
        {
            Error = $"Não deu para listar os jogos: {ex.Message}";
        }
        finally
        {
            IsBusy = false;
        }
    }

    private void LoadPresets()
    {
        Presets.Clear();
        var dir = engine.RepoRoot is null ? null : Path.Combine(engine.RepoRoot, "configs", "games");
        if (dir is null || !Directory.Exists(dir))
        {
            return;
        }
        foreach (var file in Directory.GetFiles(dir, "*.json").Order(StringComparer.OrdinalIgnoreCase))
        {
            using var fs = File.OpenRead(file);
            var name = JsonDocument.Parse(fs).RootElement.TryGetProperty("name", out var n) ? n.GetString() : null;
            Presets.Add(new Preset(name ?? Path.GetFileNameWithoutExtension(file), file));
        }
        SelectedPreset ??= Presets.FirstOrDefault();
    }

    [RelayCommand]
    private Task Create() => RunAsync(["game", "new", "--name", NewName.Trim(), "--rom", NewRom.Trim()],
        NewName.Trim().Length == 0 || NewRom.Trim().Length == 0 ? "Dê um nome e escolha a ROM." : null);

    [RelayCommand]
    private Task Import() => RunAsync(
        SelectedPreset is null ? [] : ["game", "import", SelectedPreset.Path, "--rom", NewRom.Trim()],
        SelectedPreset is null ? "Escolha um preset." : NewRom.Trim().Length == 0 ? "Escolha a ROM do preset." : null);

    private async Task RunAsync(List<string> args, string? invalid)
    {
        if (invalid is not null)
        {
            Error = invalid;
            return;
        }
        IsBusy = true;
        try
        {
            var result = await EngineProcess.RunJsonAsync(engine, args, CancellationToken.None);
            if (!result.Ok)
            {
                Error = result.Reason();
                return;
            }
            using var doc = JsonDocument.Parse(result.Stdout);
            var id = doc.RootElement.GetProperty("id").GetString() ?? "";
            NewName = "";
            Error = null;
            await RefreshAsync();
            onCreated(id);
        }
        catch (Exception ex) when (ex is JsonException or KeyNotFoundException or InvalidOperationException)
        {
            Error = ex.Message;
        }
        finally
        {
            IsBusy = false;
        }
    }
}
