using System.Collections.ObjectModel;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using RainbowGradient.Desktop.Engine;

namespace RainbowGradient.Desktop.ViewModels;

public sealed record CheckRow(string Label, string Value, bool IsOk, bool IsAttention, bool IsBlocked);

public sealed partial class OverviewViewModel(EngineInfo engine) : ObservableObject
{
    public ObservableCollection<CheckRow> Checks { get; } = [];
    public ObservableCollection<PendingItem> Pending { get; } = [];

    public Action? OpenVision { get; set; }

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(HasChecks))]
    private bool isLoading;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(HasError))]
    private string? error;

    [ObservableProperty]
    private bool integrationBlocked;

    [ObservableProperty]
    private string pendingSummary = "";

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(HasTraining))]
    private TrainingSummary? training;

    public bool HasTraining => Training is not null;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(HasChampion))]
    private ChampionInfo? champion;

    public bool HasChampion => Champion is not null;

    public bool HasError => Error is not null;
    public bool HasChecks => !IsLoading && Checks.Count > 0;
    public string RepoText => engine.RepoRoot ?? "repositório não encontrado";

    [RelayCommand]
    public async Task RefreshAsync()
    {
        IsLoading = true;
        Error = null;
        try
        {
            LoadPending();
            if (!engine.IsReady)
            {
                Error = engine.Problem;
                return;
            }
            var report = await DoctorRunner.RunAsync(engine, CancellationToken.None);
            Checks.Clear();
            foreach (var c in report.Checks)
            {
                Checks.Add(new CheckRow(c.Label, c.Value, c.State == CheckState.Ok, c.State == CheckState.Attention,
                    c.State == CheckState.Blocked));
            }
            IntegrationBlocked = report.IntegrationBlocked;
            var dataDir = report.Checks.FirstOrDefault(c => c.Label == "Pasta de dados")?.Value;
            Training = dataDir is null ? null : TrainingRuns.Latest(dataDir);
            Champion = dataDir is null ? null : RunFiles.Champion(dataDir);
        }
        catch (Exception ex) when (ex is InvalidOperationException or IOException or System.Text.Json.JsonException
                                       or System.ComponentModel.Win32Exception)
        {
            Error = $"Diagnóstico falhou: {ex.Message}";
        }
        finally
        {
            IsLoading = false;
            OnPropertyChanged(nameof(HasChecks));
        }
    }

    private void LoadPending()
    {
        Pending.Clear();
        if (engine.PendingFile is { } file && File.Exists(file))
        {
            foreach (var p in PendingItems.ParseOpen(File.ReadAllText(file)))
            {
                Pending.Add(p);
            }
        }
        PendingSummary = Pending.Count switch
        {
            0 => "Nenhuma pendência aberta.",
            1 => "1 pendência aberta.",
            var n => $"{n} pendências abertas.",
        };
    }

    [RelayCommand]
    private void ShowVision() => OpenVision?.Invoke();
}
