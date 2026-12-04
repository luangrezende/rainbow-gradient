using Avalonia;
using Avalonia.Controls;
using Avalonia.Media;
using Avalonia.Media.Imaging;

namespace SnesGym.Desktop.Views;

/// <summary>Frame do emulador em escala inteira quando cabe, com o recorte que a rede recebe em contorno.</summary>
public sealed class FrameView : Control
{
    public static readonly StyledProperty<Bitmap?> SourceProperty =
        AvaloniaProperty.Register<FrameView, Bitmap?>(nameof(Source));

    public static readonly StyledProperty<IReadOnlyList<double>?> ViewportProperty =
        AvaloniaProperty.Register<FrameView, IReadOnlyList<double>?>(nameof(Viewport));

    static FrameView() => AffectsRender<FrameView>(SourceProperty, ViewportProperty);

    public Bitmap? Source
    {
        get => GetValue(SourceProperty);
        set => SetValue(SourceProperty, value);
    }

    public IReadOnlyList<double>? Viewport
    {
        get => GetValue(ViewportProperty);
        set => SetValue(ViewportProperty, value);
    }

    public override void Render(DrawingContext ctx)
    {
        if (Source is not { } bmp || Bounds.Width < 4 || Bounds.Height < 4)
        {
            return;
        }
        var size = bmp.Size;
        var scale = Math.Min(Bounds.Width / size.Width, Bounds.Height / size.Height);
        if (scale >= 1)
        {
            scale = Math.Floor(scale);
        }
        var w = size.Width * scale;
        var h = size.Height * scale;
        var dest = new Rect((Bounds.Width - w) / 2, (Bounds.Height - h) / 2, w, h);
        using (ctx.PushRenderOptions(new RenderOptions { BitmapInterpolationMode = BitmapInterpolationMode.None }))
        {
            ctx.DrawImage(bmp, new Rect(size), dest);
        }
        if (Viewport is { Count: 4 } v && !(v[0] <= 0 && v[1] <= 0 && v[2] >= 1 && v[3] >= 1))
        {
            var accent = this.TryFindResource("AccentBrush", ActualThemeVariant, out var b) && b is IBrush brush ? brush : Brushes.DeepSkyBlue;
            var rect = new Rect(dest.X + v[0] * w, dest.Y + v[1] * h, (v[2] - v[0]) * w, (v[3] - v[1]) * h);
            ctx.DrawRectangle(null, new Pen(accent, 2), rect.Deflate(1));
        }
    }
}
