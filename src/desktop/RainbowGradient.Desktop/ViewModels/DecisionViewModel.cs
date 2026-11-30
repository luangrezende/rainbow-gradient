using System.Collections.ObjectModel;
using System.Globalization;
using Avalonia.Media.Imaging;
using CommunityToolkit.Mvvm.ComponentModel;
using RainbowGradient.Desktop.Engine;

namespace RainbowGradient.Desktop.ViewModels;

public sealed record ButtonChip(string Label, string Meaning, bool IsOn);

public sealed record ProbabilityRow(string Label, string Percent, double BarWidth, bool IsChosen);

public sealed record TermRow(string Name, string Value, bool IsPenalty, bool IsGain);

/// <summary>Uma decisão da policy pronta para a tela: nada é calculado aqui além de formatar.</summary>
public sealed partial class DecisionViewModel : ObservableObject
{
    private const double BarMax = 180;
    private static readonly CultureInfo Pt = CultureInfo.GetCultureInfo("pt-BR");

    private static readonly (string Button, string Label, string Meaning)[] SnesButtons =
    [
        ("Left", "◀", "esquerda"),
        ("Right", "▶", "direita"),
        ("B", "B", "acelera"),
        ("Y", "Y", "freia"),
        ("R", "R", "pulo"),
        ("A", "A", "item"),
    ];

    private static readonly Dictionary<string, string> TermNames = new()
    {
        ["progress"] = "Progresso na pista",
        ["checkpoint"] = "Checkpoint",
        ["lap"] = "Volta completa",
        ["finish"] = "Chegada",
        ["time"] = "Tempo",
        ["reverse"] = "Contramão",
        ["stall"] = "Parado",
        ["fall"] = "Queda",
        ["offroad"] = "Fora da pista (areia)",
    };

    public ObservableCollection<ButtonChip> Buttons { get; } = [];
    public ObservableCollection<ProbabilityRow> Probabilities { get; } = [];
    public ObservableCollection<TermRow> StepTerms { get; } = [];
    public ObservableCollection<TermRow> EpisodeTerms { get; } = [];

    [ObservableProperty]
    private Bitmap? netFrame;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(HasData))]
    private string actionLabel = "";

    [ObservableProperty]
    private string valueText = "–";

    [ObservableProperty]
    private string progressText = "–";

    [ObservableProperty]
    private string episodeText = "–";

    [ObservableProperty]
    private string stepRewardText = "–";

    [ObservableProperty]
    private string episodeRewardText = "–";

    [ObservableProperty]
    private string flagsText = "";

    public bool HasData => ActionLabel.Length > 0;

    public void Update(DecisionSnapshot d, Bitmap? net, int checkpointsPerLap = 30)
    {
        var old = NetFrame;
        NetFrame = net;
        if (!ReferenceEquals(old, net))
        {
            old?.Dispose();
        }
        ActionLabel = d.ActionLabel;
        ValueText = d.Value.ToString("+0.00;-0.00", Pt);
        var laps = checkpointsPerLap > 0 ? d.Checkpoints / checkpointsPerLap : 0;
        ProgressText = $"{d.Checkpoints.ToString("0.#", Pt)} checkpoints ({laps.ToString("0.0", Pt)} voltas de pista) · {d.Laps} voltas completas";
        EpisodeText = $"episódio {d.Episode.ToString("N0", Pt)} · passo {d.Step.ToString("N0", Pt)}";
        StepRewardText = d.RewardTerms.Values.Sum().ToString("+0.000;-0.000", Pt);
        EpisodeRewardText = d.EpisodeTerms.Values.Sum().ToString("+0.00;-0.00", Pt);
        FlagsText = d.Flags.Length == 0 ? "" : "Sinais: " + string.Join(", ", d.Flags);

        Buttons.Clear();
        foreach (var (button, label, meaning) in SnesButtons)
        {
            Buttons.Add(new ButtonChip(label, meaning, d.Buttons.Contains(button)));
        }
        Probabilities.Clear();
        foreach (var (p, i) in d.Probs.Select((p, i) => (p, i)))
        {
            Probabilities.Add(new ProbabilityRow(p.Label, p.P.ToString("P0", Pt), Math.Max(1, p.P * BarMax), i == d.Action));
        }
        Fill(StepTerms, d.RewardTerms, "+0.000;-0.000");
        Fill(EpisodeTerms, d.EpisodeTerms, "+0.00;-0.00");
    }

    private static void Fill(ObservableCollection<TermRow> rows, Dictionary<string, double> terms, string format)
    {
        rows.Clear();
        foreach (var (key, value) in terms.OrderByDescending(t => t.Value))
        {
            rows.Add(new TermRow(TermNames.GetValueOrDefault(key, key), value.ToString(format, Pt), value < 0, value > 0));
        }
    }

    public static Bitmap? Decode(string? base64)
    {
        if (string.IsNullOrEmpty(base64))
        {
            return null;
        }
        using var ms = new MemoryStream(Convert.FromBase64String(base64));
        return new Bitmap(ms);
    }
}
