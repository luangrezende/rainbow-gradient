using Avalonia;
using Avalonia.Controls.ApplicationLifetimes;
using Avalonia.Markup.Xaml;
using SnesGym.Desktop.Engine;
using SnesGym.Desktop.ViewModels;
using SnesGym.Desktop.Views;

namespace SnesGym.Desktop;

public sealed class App : Application
{
    public override void Initialize() => AvaloniaXamlLoader.Load(this);

    public override void OnFrameworkInitializationCompleted()
    {
        if (ApplicationLifetime is IClassicDesktopStyleApplicationLifetime desktop)
        {
            var vm = new MainViewModel(EngineLocator.Find(AppContext.BaseDirectory));
            var window = new MainWindow { DataContext = vm };
            window.Closing += async (_, _) => await vm.DisposeAsync();
            desktop.MainWindow = window;
            _ = vm.StartAsync();
        }
        base.OnFrameworkInitializationCompleted();
    }
}
