using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.Platform.Storage;
using SnesGym.Desktop.ViewModels;

namespace SnesGym.Desktop.Views;

public sealed partial class EnvironmentView : UserControl
{
    public EnvironmentView() => InitializeComponent();

    private async void OnBrowseEmuHawk(object? sender, RoutedEventArgs e)
    {
        if (DataContext is not EnvironmentViewModel vm || TopLevel.GetTopLevel(this)?.StorageProvider is not { } storage)
        {
            return;
        }
        var files = await storage.OpenFilePickerAsync(new FilePickerOpenOptions
        {
            Title = "EmuHawk.exe",
            FileTypeFilter = [new FilePickerFileType("EmuHawk") { Patterns = ["EmuHawk.exe"] }],
        });
        if (files.Count > 0 && files[0].TryGetLocalPath() is { } path)
        {
            vm.EmuHawkPath = path;
        }
    }
}
