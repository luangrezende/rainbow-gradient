using Avalonia.Controls;

namespace RainbowGradient.Desktop.Views;

public sealed partial class MainWindow : Window
{
    public MainWindow() => InitializeComponent();

    protected override void OnOpened(EventArgs e)
    {
        base.OnOpened(e);
        WindowChrome.Apply(this);
    }
}
