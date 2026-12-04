using Avalonia.Data.Converters;
using Avalonia.Media;

namespace SnesGym.Desktop.ViewModels;

public static class Converters
{
    public static readonly IValueConverter BoldWhen =
        new FuncValueConverter<bool, FontWeight>(on => on ? FontWeight.SemiBold : FontWeight.Normal);
}
