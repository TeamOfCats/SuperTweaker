using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Media;

namespace SuperTweaker;

internal static class Dialogs
{
    public static void Info(Window owner, string title, string body)
    {
        Show(owner, title, body, MessageBoxButton.OK);
    }

    public static bool Confirm(Window owner, string title, string body)
    {
        return Show(owner, title, body, MessageBoxButton.OKCancel) == MessageBoxResult.OK;
    }

    public static MessageBoxResult Ask(Window owner, string title, string body)
    {
        return Show(owner, title, body, MessageBoxButton.YesNoCancel);
    }

    public static void Popover(FrameworkElement anchor, string title, string body)
    {
        var popup = new Popup
        {
            PlacementTarget = anchor,
            Placement = PlacementMode.Bottom,
            StaysOpen = false,
            AllowsTransparency = true,
        };
        var panel = new Border
        {
            Background = Brushes.White,
            BorderBrush = Brushes.Gray,
            BorderThickness = new Thickness(1),
            Padding = new Thickness(12),
            MaxWidth = 360,
            Child = new StackPanel
            {
                Children =
                {
                    new TextBlock { Text = title, FontWeight = FontWeights.SemiBold, TextWrapping = TextWrapping.Wrap },
                    new TextBlock { Text = body, TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 6, 0, 0) },
                },
            },
        };
        popup.Child = panel;
        popup.IsOpen = true;
    }

    private static MessageBoxResult Show(Window owner, string title, string body, MessageBoxButton buttons)
    {
        var result = MessageBoxResult.Cancel;
        var window = new Window
        {
            Title = title,
            Owner = owner,
            Width = 520,
            Height = 360,
            WindowStartupLocation = WindowStartupLocation.CenterOwner,
            ResizeMode = ResizeMode.CanResize,
        };
        var root = new DockPanel { Margin = new Thickness(16) };
        var actions = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right };
        DockPanel.SetDock(actions, Dock.Bottom);
        void Add(string label, MessageBoxResult value, bool isDefault = false)
        {
            var button = new Button { Content = label, MinWidth = 88, Margin = new Thickness(8, 8, 0, 0), IsDefault = isDefault };
            button.Click += (_, _) => { result = value; window.DialogResult = true; };
            actions.Children.Add(button);
        }
        if (buttons == MessageBoxButton.OK)
        {
            Add("OK", MessageBoxResult.OK, true);
        }
        else if (buttons == MessageBoxButton.OKCancel)
        {
            Add("OK", MessageBoxResult.OK, true);
            Add("Cancel", MessageBoxResult.Cancel);
        }
        else
        {
            Add("Yes", MessageBoxResult.Yes, true);
            Add("No", MessageBoxResult.No);
            Add("Cancel", MessageBoxResult.Cancel);
        }
        root.Children.Add(actions);
        root.Children.Add(new ScrollViewer
        {
            Content = new TextBlock { Text = body, TextWrapping = TextWrapping.Wrap },
        });
        window.Content = root;
        window.ShowDialog();
        return result;
    }
}

public sealed class ToggleSwitch : CheckBox
{
    public ToggleSwitch()
    {
        Width = 40;
        Height = 20;
        VerticalAlignment = VerticalAlignment.Center;
    }
}
