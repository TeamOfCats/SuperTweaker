using System.Diagnostics;
using System.IO;
using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using SuperTweaker.Core;

namespace SuperTweaker;

public partial class MainWindow : MicaWPF.Controls.MicaWindow
{
    private readonly Engine _engine;
    private readonly Dictionary<string, Preset> _presets;
    private readonly Dictionary<string, string> _status = new();
    private string _lang = "ru";
    private string _theme = "native";
    private string _page = "quick";
    private string _query = "";
    private Tweak? _selected;
    private bool _syncing;

    private static readonly (string Key, string Ru, string En)[] Nav =
    {
        ("quick", "Быстрая настройка", "Quick Setup"),
        ("presets", "Подборки", "Collections"),
        ("system", "Система и производительность", "System & Performance"),
        ("privacy", "Конфиденциальность", "Privacy"),
        ("ui-explorer", "Интерфейс", "UI & Explorer"),
        ("network", "Сеть", "Network"),
        ("gaming", "Игры, звук и GPU", "Gaming, Audio & GPU"),
        ("services", "Службы", "Services"),
        ("power", "Питание", "Power"),
        ("cleanup", "Очистка", "Cleanup"),
        ("security-update", "Безопасность", "Security"),
        ("tools", "Каталог инструментов", "Tools catalog"),
        ("tools-page", "Инструменты", "Tools"),
        ("backups", "Резервные копии и откат", "Backups & Restore"),
        ("settings", "Настройки", "Settings"),
        ("about", "О программе", "About"),
    };

    public MainWindow()
    {
        InitializeComponent();
        _engine = new Engine(App.FindCatalog());
        _presets = _engine.LoadPresets();
        LoadSettings();
        ApplyTheme();
        RebuildNav();
        NavList.SelectedIndex = 0;
        Title = _engine.IsAdministrator()
            ? (_lang == "ru" ? "SuperTweaker — администратор" : "SuperTweaker — administrator")
            : "SuperTweaker";
        SubtitleText.Text = _engine.IsAdministrator() ? "3.1.0 · admin" : "3.1.0";
        RestartExplorerButton.Content = _lang == "ru" ? "Перезапустить Проводник" : "Restart Explorer";
    }

    private string SettingsPath => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
        "SuperTweaker", "settings.json");

    private void LoadSettings()
    {
        try
        {
            if (!File.Exists(SettingsPath)) return;
            using var doc = JsonDocument.Parse(File.ReadAllText(SettingsPath));
            if (doc.RootElement.TryGetProperty("lang", out var lang)) _lang = lang.GetString() ?? "ru";
            if (doc.RootElement.TryGetProperty("theme", out var theme)) _theme = theme.GetString() ?? "native";
        }
        catch (Exception ex)
        {
            StatusText.Text = ex.Message;
        }
    }

    private void SaveSettings()
    {
        Directory.CreateDirectory(Path.GetDirectoryName(SettingsPath)!);
        File.WriteAllText(SettingsPath, JsonSerializer.Serialize(new { lang = _lang, theme = _theme }));
    }

    private void ApplyTheme()
    {
        var source = _theme switch
        {
            "workshop" => "Themes/Workshop.xaml",
            "terminal" => "Themes/Terminal.xaml",
            "contrast" => "Themes/Contrast.xaml",
            _ => "Themes/Native.xaml",
        };
        Resources.MergedDictionaries.Clear();
        Resources.MergedDictionaries.Add(new ResourceDictionary { Source = new Uri(source, UriKind.Relative) });
        Background = (Brush)FindResource("StPanel");
    }

    private void RebuildNav()
    {
        NavList.Items.Clear();
        foreach (var item in Nav)
        {
            NavList.Items.Add(_lang == "ru" ? item.Ru : item.En);
        }
    }

    private void NavList_SelectionChanged(object sender, SelectionChangedEventArgs e)
    {
        if (NavList.SelectedIndex < 0) return;
        _page = Nav[NavList.SelectedIndex].Key;
        Render();
        RefreshVisibleStatus();
    }

    private void SearchBox_TextChanged(object sender, TextChangedEventArgs e)
    {
        _query = SearchBox.Text.Trim();
        Render();
    }

    private void Render()
    {
        ContentPanel.Children.Clear();
        InspectorPanel.Children.Clear();
        if (_page == "about") { RenderAbout(); return; }
        if (_page == "presets") { RenderPresets(); return; }
        if (_page == "tools-page") { RenderTools(); return; }
        if (_page == "settings") { RenderSettings(); return; }
        if (_page == "backups") { RenderBackups(); return; }

        IEnumerable<Tweak> items = _engine.Tweaks.Values;
        if (!string.IsNullOrEmpty(_query))
        {
            items = items.Where(Matches);
        }
        else if (_page == "quick" && _presets.TryGetValue("quick", out var quick))
        {
            var ids = quick.Tweaks.GetValueOrDefault("windows") ?? new List<string>();
            items = items.Where(t => ids.Contains(t.Id) && _status.GetValueOrDefault(t.Id) != "applied");
        }
        else
        {
            items = items.Where(t => t.UiCategory == _page);
        }

        var list = items.OrderBy(t => t.Id).ToList();
        ContentPanel.Children.Add(new TextBlock
        {
            Text = $"{list.Count} · {(_lang == "ru" ? "твиков" : "tweaks")}",
            Foreground = (Brush)FindResource("StMuted"),
            Margin = new Thickness(0, 0, 0, 8),
        });
        foreach (var tweak in list)
        {
            ContentPanel.Children.Add(BuildRow(tweak));
        }
        if (_selected != null) ShowInspector(_selected);
    }

    private bool Matches(Tweak tweak)
    {
        var blob = $"{tweak.Id} {tweak.Title.For(_lang)} {tweak.Description.For(_lang)} {tweak.Apply} {string.Join(' ', tweak.Tags)} {string.Join(' ', tweak.AppliesTo)}";
        return blob.Contains(_query, StringComparison.OrdinalIgnoreCase);
    }

    private UIElement BuildRow(Tweak tweak)
    {
        var border = new Border
        {
            Padding = new Thickness(10, 8, 10, 8),
            Margin = new Thickness(0, 0, 0, 4),
            BorderBrush = (Brush)FindResource("StLine"),
            BorderThickness = new Thickness(0, 0, 0, 1),
            Cursor = System.Windows.Input.Cursors.Hand,
        };
        var grid = new Grid { MinHeight = 42 };
        grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        grid.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        var text = new StackPanel();
        text.Children.Add(new TextBlock
        {
            Text = tweak.Title.For(_lang),
            FontSize = 14,
            Foreground = (Brush)FindResource("StInk"),
            FontFamily = (FontFamily)FindResource("StFont"),
        });
        text.Children.Add(new TextBlock
        {
            Text = tweak.Description.For(_lang),
            FontSize = 11,
            TextWrapping = TextWrapping.Wrap,
            Foreground = (Brush)FindResource("StMuted"),
            Margin = new Thickness(0, 2, 0, 0),
        });
        Grid.SetColumn(text, 0);
        grid.Children.Add(text);

        FrameworkElement control;
        if (tweak.ControlType == "info")
        {
            control = new TextBlock { Text = _lang == "ru" ? "Справка" : "Info", VerticalAlignment = VerticalAlignment.Center, Foreground = (Brush)FindResource("StMuted") };
        }
        else if (tweak.ControlType == "action" || !tweak.Reversible)
        {
            var btn = new Button { Content = _lang == "ru" ? "Выполнить" : "Run", MinWidth = 88 };
            btn.Click += (_, _) => ApplyTweak(tweak);
            control = btn;
        }
        else
        {
            var toggle = new CheckBox { VerticalAlignment = VerticalAlignment.Center };
            _syncing = true;
            toggle.IsChecked = _status.GetValueOrDefault(tweak.Id) == "applied";
            _syncing = false;
            toggle.Checked += (_, _) => { if (!_syncing) ApplyTweak(tweak); };
            toggle.Unchecked += (_, _) => { if (!_syncing) UndoTweak(tweak); };
            control = toggle;
        }
        Grid.SetColumn(control, 1);
        grid.Children.Add(control);
        border.Child = grid;
        border.MouseLeftButtonUp += (_, _) => { _selected = tweak; ShowInspector(tweak); };
        return border;
    }

    private void ShowInspector(Tweak tweak)
    {
        InspectorPanel.Children.Clear();
        InspectorPanel.Children.Add(new TextBlock { Text = tweak.Title.For(_lang), FontSize = 16, FontWeight = FontWeights.SemiBold, TextWrapping = TextWrapping.Wrap, Foreground = (Brush)FindResource("StInk") });
        InspectorPanel.Children.Add(new TextBlock { Text = tweak.Id, FontSize = 11, Margin = new Thickness(0, 4, 0, 8), Foreground = (Brush)FindResource("StMuted") });
        InspectorPanel.Children.Add(new TextBlock { Text = tweak.Description.For(_lang), TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 0, 0, 8) });
        InspectorPanel.Children.Add(new TextBlock { Text = $"{tweak.Risk} · {(tweak.RequiresAdmin ? "admin" : "user")} · {tweak.RequiresRestart}", FontSize = 12, Foreground = (Brush)FindResource("StMuted") });
        if (tweak.AppliesTo.Count > 0)
        {
            InspectorPanel.Children.Add(new TextBlock { Text = string.Join(", ", tweak.AppliesTo), FontSize = 12, Margin = new Thickness(0, 4, 0, 8) });
        }
        InspectorPanel.Children.Add(new TextBlock { Text = tweak.Apply, TextWrapping = TextWrapping.Wrap, FontFamily = new FontFamily("Consolas"), FontSize = 11, Margin = new Thickness(0, 8, 0, 0) });
    }

    private void ApplyTweak(Tweak tweak)
    {
        _engine.EnsureBaseline(new[] { tweak.Id });
        CommandResult result;
        if (tweak.RequiresAdmin && !_engine.IsAdministrator())
        {
            try
            {
                App.ElevateHelper(tweak.Id, "apply");
                result = new CommandResult { ExitCode = 0 };
            }
            catch (Exception ex)
            {
                result = new CommandResult { ExitCode = 1, Stderr = ex.Message, ExceptionType = ex.GetType().Name };
            }
        }
        else
        {
            result = _engine.Apply(tweak.Id, "apply");
        }
        if (result.ExitCode != 0)
        {
            MessageBox.Show(result.Stderr, _lang == "ru" ? "Ошибка" : "Error");
        }
        else
        {
            _status[tweak.Id] = "applied";
        }
        Render();
    }

    private void RefreshVisibleStatus()
    {
        IEnumerable<Tweak> items = _engine.Tweaks.Values;
        if (!string.IsNullOrEmpty(_query))
        {
            items = items.Where(Matches);
        }
        else if (_page == "quick" && _presets.TryGetValue("quick", out var quick))
        {
            var ids = quick.Tweaks.GetValueOrDefault("windows") ?? new List<string>();
            items = items.Where(t => ids.Contains(t.Id));
        }
        else if (_page is "presets" or "about" or "settings" or "backups" or "tools-page")
        {
            return;
        }
        else
        {
            items = items.Where(t => t.UiCategory == _page);
        }
        foreach (var tweak in items)
        {
            if (tweak.ControlType == "info" || string.IsNullOrWhiteSpace(tweak.CheckApplied)) continue;
            var result = _engine.Apply(tweak.Id, "status");
            _status[tweak.Id] = result.Stdout.Contains(tweak.CheckApplied, StringComparison.OrdinalIgnoreCase) ? "applied" : "idle";
        }
        Render();
    }

    private void UndoTweak(Tweak tweak)
    {
        if (!tweak.Reversible) return;
        try
        {
            if (tweak.RequiresAdmin && !_engine.IsAdministrator())
            {
                App.ElevateHelper(tweak.Id, "restore");
            }
            else
            {
                var result = _engine.Apply(tweak.Id, "restore");
                if (result.ExitCode != 0)
                {
                    MessageBox.Show(result.Stderr, _lang == "ru" ? "Ошибка" : "Error");
                    return;
                }
            }
            _status[tweak.Id] = "idle";
        }
        catch (Exception ex)
        {
            MessageBox.Show(ex.Message, _lang == "ru" ? "Ошибка" : "Error");
        }
        Render();
    }

    private void RenderPresets()
    {
        foreach (var id in new[] { "video", "gaming", "streaming", "audio", "dev", "privacy", "battery", "clean" })
        {
            if (!_presets.TryGetValue(id, out var preset)) continue;
            var ids = preset.Tweaks.GetValueOrDefault("windows") ?? new List<string>();
            var panel = new StackPanel { Margin = new Thickness(0, 0, 0, 14) };
            panel.Children.Add(new TextBlock { Text = preset.Title.For(_lang), FontSize = 15, FontWeight = FontWeights.SemiBold, Foreground = (Brush)FindResource("StInk") });
            panel.Children.Add(new TextBlock { Text = $"{preset.Summary.For(_lang)} · {ids.Count}", FontSize = 12, Foreground = (Brush)FindResource("StMuted"), TextWrapping = TextWrapping.Wrap });
            var buttons = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 6, 0, 0) };
            var apply = new Button { Content = _lang == "ru" ? "Применить" : "Apply", Margin = new Thickness(0, 0, 8, 0) };
            apply.Click += (_, _) =>
            {
                var preview = string.Join("\n", ids.Select(tid => _engine.Tweaks.TryGetValue(tid, out var tw) ? tw.Apply : tid));
                if (MessageBox.Show(preview, preset.Title.For(_lang), MessageBoxButton.OKCancel) == MessageBoxResult.OK)
                {
                    foreach (var tid in ids)
                    {
                        if (_engine.Tweaks.TryGetValue(tid, out var tw)) ApplyTweak(tw);
                    }
                }
            };
            var export = new Button { Content = _lang == "ru" ? "Экспорт скрипта" : "Export script" };
            export.Click += (_, _) => ExportPreset(id, ids);
            buttons.Children.Add(apply);
            buttons.Children.Add(export);
            panel.Children.Add(buttons);
            ContentPanel.Children.Add(panel);
        }
    }

    private void ExportPreset(string presetId, List<string> ids)
    {
        var tweaks = ids.Where(id => _engine.Tweaks.ContainsKey(id)).Select(id => _engine.Tweaks[id]);
        var dest = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SuperTweaker", $"supertweaker-{presetId}.ps1");
        Directory.CreateDirectory(Path.GetDirectoryName(dest)!);
        File.WriteAllText(dest, ScriptExport.Render(tweaks, "windows", "ps1"));
        MessageBox.Show(dest, _lang == "ru" ? "Скрипт записан" : "Script written");
    }

    private void RenderAbout()
    {
        ContentPanel.Children.Add(new TextBlock { Text = "SuperTweaker", FontSize = 22, FontWeight = FontWeights.SemiBold, Foreground = (Brush)FindResource("StInk") });
        ContentPanel.Children.Add(new TextBlock { Text = "Version 3.1.0", Margin = new Thickness(0, 4, 0, 12), Foreground = (Brush)FindResource("StMuted") });
        ContentPanel.Children.Add(new TextBlock
        {
            TextWrapping = TextWrapping.Wrap,
            Text = _lang == "ru"
                ? "Спасибо Марку Аддерли (Mark Adderly), автору MakuTweaker. SuperTweaker вдохновлён MakuTweaker. Марк лично разрешил использовать идеи и наработки MakuTweaker."
                : "Thanks to Mark Adderly, the author of MakuTweaker. SuperTweaker is inspired by MakuTweaker. Mark personally gave permission to use MakuTweaker's ideas and work.",
        });
        var link = new Button { Content = "https://github.com/MarkAdderly/MakuTweaker", HorizontalAlignment = HorizontalAlignment.Left, Margin = new Thickness(0, 8, 0, 0) };
        link.Click += (_, _) => Process.Start(new ProcessStartInfo("https://github.com/MarkAdderly/MakuTweaker") { UseShellExecute = true });
        ContentPanel.Children.Add(link);
    }

    private void RenderSettings()
    {
        ContentPanel.Children.Add(new TextBlock { Text = _lang == "ru" ? "Язык" : "Language", FontWeight = FontWeights.SemiBold });
        var lang = new ComboBox { Width = 160, HorizontalAlignment = HorizontalAlignment.Left, Margin = new Thickness(0, 6, 0, 12) };
        lang.Items.Add("ru");
        lang.Items.Add("en");
        lang.SelectedItem = _lang;
        lang.SelectionChanged += (_, _) =>
        {
            if (lang.SelectedItem is string value)
            {
                _lang = value;
                SaveSettings();
                RebuildNav();
                NavList.SelectedIndex = Math.Max(0, Array.FindIndex(Nav, n => n.Key == "settings"));
            }
        };
        ContentPanel.Children.Add(lang);
        ContentPanel.Children.Add(new TextBlock { Text = _lang == "ru" ? "Оформление" : "Appearance", FontWeight = FontWeights.SemiBold });
        var theme = new ComboBox { Width = 220, HorizontalAlignment = HorizontalAlignment.Left, Margin = new Thickness(0, 6, 0, 12) };
        foreach (var name in new[] { "native", "workshop", "terminal", "contrast" }) theme.Items.Add(name);
        theme.SelectedItem = _theme;
        theme.SelectionChanged += (_, _) =>
        {
            if (theme.SelectedItem is string value)
            {
                _theme = value;
                SaveSettings();
                ApplyTheme();
                Render();
            }
        };
        ContentPanel.Children.Add(theme);
        ContentPanel.Children.Add(new TextBlock
        {
            TextWrapping = TextWrapping.Wrap,
            Foreground = (Brush)FindResource("StMuted"),
            Text = _lang == "ru"
                ? "По умолчанию используется нативный вид Windows (Mica). Остальные темы необязательны."
                : "The default look is native Windows Mica. Other themes are optional.",
        });
    }

    private void RenderBackups()
    {
        var data = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SuperTweaker");
        Directory.CreateDirectory(data);
        ContentPanel.Children.Add(new TextBlock { Text = data, TextWrapping = TextWrapping.Wrap });
        var open = new Button { Content = _lang == "ru" ? "Открыть папку данных" : "Open data folder", HorizontalAlignment = HorizontalAlignment.Left, Margin = new Thickness(0, 8, 0, 0) };
        open.Click += (_, _) => Process.Start(new ProcessStartInfo(data) { UseShellExecute = true });
        ContentPanel.Children.Add(open);
    }

    private void RenderTools()
    {
        ContentPanel.Children.Add(new TextBlock { Text = Environment.OSVersion.ToString() });
        try
        {
            foreach (var proc in Process.GetProcesses().Take(20))
            {
                ContentPanel.Children.Add(new TextBlock { Text = $"{proc.Id} {proc.ProcessName}" });
            }
        }
        catch (Exception ex)
        {
            ContentPanel.Children.Add(new TextBlock { Text = ex.Message });
        }
    }

    private void RestartExplorer_Click(object sender, RoutedEventArgs e)
    {
        try
        {
            foreach (var proc in Process.GetProcessesByName("explorer")) proc.Kill();
            Process.Start("explorer.exe");
        }
        catch (Exception ex)
        {
            MessageBox.Show(ex.Message);
        }
    }
}
