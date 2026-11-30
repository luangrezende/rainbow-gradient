using Avalonia;
using Avalonia.Controls.ApplicationLifetimes;
using Avalonia.Markup.Xaml;
using RainbowGradient.Desktop.Engine;
using RainbowGradient.Desktop.ViewModels;
using RainbowGradient.Desktop.Views;

namespace RainbowGradient.Desktop;

public sealed class App : Application
{
    public override void Initialize() => AvaloniaXamlLoader.Load(this);

    public override void OnFrameworkInitializationCompleted()
    {
        if (ApplicationLifetime is IClassicDesktopStyleApplicationLifetime desktop)
        {
            var engine = EngineLocator.Find(AppContext.BaseDirectory);
            var vm = new MainViewModel(engine);
            var window = new MainWindow { DataContext = vm };
            window.Closing += async (_, _) => await vm.DisposeAsync();
            desktop.MainWindow = window;
            _ = vm.Overview.RefreshAsync();
        }
        base.OnFrameworkInitializationCompleted();
    }
}
