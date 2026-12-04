using System.Collections.ObjectModel;
using System.Globalization;
using Avalonia.Media.Imaging;
using CommunityToolkit.Mvvm.ComponentModel;
using SnesGym.Desktop.Engine;

namespace SnesGym.Desktop.ViewModels;

public sealed record ProbabilityRow(string Label, string Percent, double BarWidth, bool IsChosen);

public sealed record TermRow(string Name, string Value, bool IsPenalty, bool IsGain);

public sealed record SignalRow(string Name, string Value);

/// <summary>O que o emulador mostra (com o recorte da rede marcado) e o que a rede recebe, já decodificados.</summary>
public sealed partial class LiveFrameViewModel : ObservableObject
{
    [ObservableProperty] [NotifyPropertyChangedFor(nameof(HasFrame))] private Bitmap? raw;
    [ObservableProperty] private Bitmap? net;
    [ObservableProperty] private IReadOnlyList<double>? viewport;

    public bool HasFrame => Raw is not null;

    public void Update(string? rawPng, string? netPng, IReadOnlyList<double>? rect)
    {
        Swap(Decode(rawPng), b => Raw = b, Raw);
        Swap(Decode(netPng), b => Net = b, Net);
        Viewport = rect;
    }

    public void Clear()
    {
        Swap(null, b => Raw = b, Raw);
        Swap(null, b => Net = b, Net);
    }

    private static void Swap(Bitmap? next, Action<Bitmap?> set, Bitmap? old)
    {
        if (next is null && old is null)
        {
            return;
        }
        set(next);
        old?.Dispose();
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

/// <summary>Uma decisão da policy pronta para a tela: nada é calculado aqui além de formatar.</summary>
public sealed partial class DecisionViewModel : ObservableObject
{
    private const double BarMax = 160;
    private static readonly CultureInfo Pt = CultureInfo.GetCultureInfo("pt-BR");

    public ObservableCollection<ProbabilityRow> Probabilities { get; } = [];
    public ObservableCollection<TermRow> StepTerms { get; } = [];
    public ObservableCollection<TermRow> EpisodeTerms { get; } = [];
    public ObservableCollection<SignalRow> Signals { get; } = [];

    [ObservableProperty] [NotifyPropertyChangedFor(nameof(HasData))] private string actionLabel = "";
    [ObservableProperty] private string buttonsText = "";
    [ObservableProperty] private string valueText = "–";
    [ObservableProperty] private string progressText = "–";
    [ObservableProperty] private string episodeText = "–";
    [ObservableProperty] private string stepRewardText = "–";
    [ObservableProperty] private string episodeRewardText = "–";
    [ObservableProperty] [NotifyPropertyChangedFor(nameof(HasFlags))] private string flagsText = "";

    public bool HasData => ActionLabel.Length > 0;
    public bool HasFlags => FlagsText.Length > 0;

    public void Update(DecisionSnapshot d, IReadOnlyDictionary<string, string> termLabels, string progressLabel)
    {
        ActionLabel = d.ActionLabel;
        ButtonsText = d.Buttons.Length == 0 ? "nenhum botão" : string.Join(" + ", d.Buttons);
        ValueText = d.Value.ToString("+0.00;-0.00", Pt);
        ProgressText = $"{d.Progress.ToString("0.#", Pt)} {progressLabel}".Trim();
        EpisodeText = $"Episódio {d.Episode.ToString("N0", Pt)}, passo {d.Step.ToString("N0", Pt)}";
        StepRewardText = d.RewardTerms.Values.Sum().ToString("+0.000;-0.000", Pt);
        EpisodeRewardText = d.EpisodeTerms.Values.Sum().ToString("+0.00;-0.00", Pt);
        FlagsText = d.Flags.Length == 0 ? "" : string.Join(", ", d.Flags);

        Probabilities.Clear();
        foreach (var (p, i) in d.Probs.Select((p, i) => (p, i)))
        {
            Probabilities.Add(new ProbabilityRow(p.Label, p.P.ToString("P0", Pt), Math.Max(1, p.P * BarMax), i == d.Action));
        }
        Fill(StepTerms, d.RewardTerms, termLabels, "+0.000;-0.000");
        Fill(EpisodeTerms, d.EpisodeTerms, termLabels, "+0.00;-0.00");
        Signals.Clear();
        foreach (var (name, value) in d.Signals)
        {
            Signals.Add(new SignalRow(name, value.ToString("0.###", Pt)));
        }
    }

    private static void Fill(ObservableCollection<TermRow> rows, Dictionary<string, double> terms,
        IReadOnlyDictionary<string, string> labels, string format)
    {
        rows.Clear();
        foreach (var (key, value) in terms.OrderByDescending(t => t.Value))
        {
            rows.Add(new TermRow(labels.GetValueOrDefault(key, key), value.ToString(format, Pt), value < 0, value > 0));
        }
    }
}
