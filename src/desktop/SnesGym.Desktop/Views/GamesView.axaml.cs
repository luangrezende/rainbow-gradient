using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.Platform.Storage;
using SnesGym.Desktop.ViewModels;

namespace SnesGym.Desktop.Views;

public sealed partial class GamesView : UserControl
{
    public GamesView() => InitializeComponent();

    private async void OnBrowseRom(object? sender, RoutedEventArgs e)
    {
        if (DataContext is not GamesViewModel vm || TopLevel.GetTopLevel(this)?.StorageProvider is not { } storage)
        {
            return;
        }
        var files = await storage.OpenFilePickerAsync(new FilePickerOpenOptions
        {
            Title = "ROM de SNES",
            FileTypeFilter = [new FilePickerFileType("ROM de SNES") { Patterns = ["*.sfc", "*.smc"] }],
        });
        if (files.Count > 0 && files[0].TryGetLocalPath() is { } path)
        {
            vm.NewRom = path;
        }
    }
}
