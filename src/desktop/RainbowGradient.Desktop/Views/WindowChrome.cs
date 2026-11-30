using System.Runtime.InteropServices;
using Avalonia.Controls;
using Avalonia.Media;

namespace RainbowGradient.Desktop.Views;

// Mesmo acabamento do My Buddy: o Windows 11 arredonda toda janela e pinta a barra no tema do sistema; aqui a janela
// pede cantos retos e a barra nas cores do app. No Windows 10 os atributos não existem e as chamadas só falham.
internal static class WindowChrome
{
    private const int DwmwaWindowCornerPreference = 33;
    private const int DwmwaBorderColor = 34;
    private const int DwmwaCaptionColor = 35;
    private const int DwmwaTextColor = 36;
    private const int DwmwcpDoNotRound = 1;

    public static void Apply(Window window)
    {
        if (Handle(window) is not { } hwnd)
        {
            return;
        }
        var preference = DwmwcpDoNotRound;
        _ = DwmSetWindowAttribute(hwnd, DwmwaWindowCornerPreference, ref preference, sizeof(int));
        Paint(window, hwnd);
        window.ActualThemeVariantChanged += (_, _) => Paint(window, hwnd);
    }

    private static void Paint(Window window, nint hwnd)
    {
        if (Solid(window, "CaptionBrush") is not { } caption || Solid(window, "OnCaptionBrush") is not { } text
            || Solid(window, "PanelAltBrush") is not { } border)
        {
            return;
        }
        var captionRef = ToColorRef(caption);
        var textRef = ToColorRef(text);
        var borderRef = ToColorRef(border);
        _ = DwmSetWindowAttribute(hwnd, DwmwaCaptionColor, ref captionRef, sizeof(int));
        _ = DwmSetWindowAttribute(hwnd, DwmwaTextColor, ref textRef, sizeof(int));
        _ = DwmSetWindowAttribute(hwnd, DwmwaBorderColor, ref borderRef, sizeof(int));
    }

    internal static int ToColorRef(Color color) => color.R | (color.G << 8) | (color.B << 16);

    private static Color? Solid(Window window, string key) =>
        window.TryFindResource(key, window.ActualThemeVariant, out var brush) && brush is ISolidColorBrush solid ? solid.Color : null;

    private static nint? Handle(Window window) =>
        OperatingSystem.IsWindowsVersionAtLeast(10, 0, 22000) && window.TryGetPlatformHandle()?.Handle is { } hwnd && hwnd != 0
            ? hwnd
            : null;

    [DllImport("dwmapi.dll")]
    [DefaultDllImportSearchPaths(DllImportSearchPath.System32)]
    private static extern int DwmSetWindowAttribute(nint hwnd, int attribute, ref int value, int size);
}
