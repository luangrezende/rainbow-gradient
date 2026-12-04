using System.Globalization;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Media;

namespace SnesGym.Desktop.Views;

/// <summary>Série bruta (fina) e série suavizada (destaque), com os tokens do tema.</summary>
public sealed class LineChart : Control
{
    public static readonly StyledProperty<IReadOnlyList<double>?> ValuesProperty =
        AvaloniaProperty.Register<LineChart, IReadOnlyList<double>?>(nameof(Values));

    public static readonly StyledProperty<IReadOnlyList<double>?> SmoothedProperty =
        AvaloniaProperty.Register<LineChart, IReadOnlyList<double>?>(nameof(Smoothed));

    public static readonly StyledProperty<string> XLabelProperty =
        AvaloniaProperty.Register<LineChart, string>(nameof(XLabel), "episódios");

    static LineChart() => AffectsRender<LineChart>(ValuesProperty, SmoothedProperty, XLabelProperty);

    public string XLabel
    {
        get => GetValue(XLabelProperty);
        set => SetValue(XLabelProperty, value);
    }

    public IReadOnlyList<double>? Values
    {
        get => GetValue(ValuesProperty);
        set => SetValue(ValuesProperty, value);
    }

    public IReadOnlyList<double>? Smoothed
    {
        get => GetValue(SmoothedProperty);
        set => SetValue(SmoothedProperty, value);
    }

    private IBrush Brush(string key, IBrush fallback) =>
        this.TryFindResource(key, ActualThemeVariant, out var b) && b is IBrush brush ? brush : fallback;

    public override void Render(DrawingContext ctx)
    {
        var w = Bounds.Width;
        var h = Bounds.Height;
        const double padLeft = 36, padRight = 8, padTop = 8, padBottom = 18;
        var plotW = w - padLeft - padRight;
        var plotH = h - padTop - padBottom;
        if (plotW <= 10 || plotH <= 10)
        {
            return;
        }
        var muted = Brush("MutedTextBrush", Brushes.Gray);
        var divider = Brush("SectionDividerBrush", Brushes.DimGray);
        var accent = Brush("AccentBrush", Brushes.DeepSkyBlue);
        var values = Values ?? [];
        var smoothed = Smoothed ?? [];
        var all = values.Concat(smoothed).ToList();
        var count = Math.Max(values.Count, smoothed.Count);
        var min = all.Count == 0 ? 0 : Math.Min(0, all.Min());
        var max = all.Count == 0 ? 1 : all.Max();
        if (max - min < 1e-9)
        {
            max = min + 1;
        }
        max += (max - min) * 0.08;
        double Y(double v) => padTop + plotH * (1 - (v - min) / (max - min));
        double X(int i, int n) => padLeft + (n <= 1 ? 0 : plotW * i / (n - 1));

        ctx.DrawLine(new Pen(divider, 1), new Point(padLeft, padTop + plotH), new Point(padLeft + plotW, padTop + plotH));
        Text(ctx, max.ToString("0.#", CultureInfo.CurrentCulture), new Point(2, padTop - 2), muted);
        Text(ctx, min.ToString("0.#", CultureInfo.CurrentCulture), new Point(2, padTop + plotH - 12), muted);
        Text(ctx, $"{count} {XLabel} →", new Point(padLeft, padTop + plotH + 2), muted);

        using (ctx.PushClip(new Rect(padLeft, padTop - 1, plotW, plotH + 2)))
        {
            DrawSeries(ctx, values, new Pen(muted, 1), X, Y);
            DrawSeries(ctx, smoothed, new Pen(accent, 2), X, Y);
        }
    }

    private static void DrawSeries(DrawingContext ctx, IReadOnlyList<double> s, Pen pen, Func<int, int, double> x,
        Func<double, double> y)
    {
        if (s.Count < 2)
        {
            return;
        }
        var geo = new StreamGeometry();
        using (var g = geo.Open())
        {
            g.BeginFigure(new Point(x(0, s.Count), y(s[0])), false);
            for (var i = 1; i < s.Count; i++)
            {
                g.LineTo(new Point(x(i, s.Count), y(s[i])));
            }
            g.EndFigure(false);
        }
        ctx.DrawGeometry(null, pen, geo);
    }

    private static void Text(DrawingContext ctx, string text, Point at, IBrush brush) =>
        ctx.DrawText(new FormattedText(text, CultureInfo.CurrentCulture, FlowDirection.LeftToRight,
            new Typeface("Segoe UI"), 11, brush), at);
}
