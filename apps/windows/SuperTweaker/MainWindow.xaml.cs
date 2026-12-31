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
    private string _mode = "simple";
    private string _page = "quick";
    private string _query = "";
    private string _filter = "all";
    private bool _syncing;
    private bool _showApplied;
    private readonly HashSet<string> _quickSelected = new();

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
        SubtitleText.Text = _engine.IsAdministrator() ? "5.0.0 · admin" : "5.0.0";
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
            if (doc.RootElement.TryGetProperty("mode", out var mode)) _mode = mode.GetString() ?? "simple";
        }
        catch (Exception)
        {
            _lang = "ru";
            _theme = "native";
        }
    }

    private void SaveSettings()
    {
        Directory.CreateDirectory(Path.GetDirectoryName(SettingsPath)!);
        File.WriteAllText(SettingsPath, JsonSerializer.Serialize(new { lang = _lang, theme = _theme, mode = _mode }));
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
        if (_theme == "native")
        {
            TryBrush("StInk", "TextFillColorPrimary");
            TryBrush("StMuted", "TextFillColorSecondary");
            TryBrush("StLine", "CardStrokeColorDefault");
        }
        Background = (Brush)FindResource("StPanel");
    }

    private void RebuildNav()
    {
        NavList.Items.Clear();
        foreach (var item in Nav)
        {
            if (item.Key is "system" or "privacy" or "ui-explorer" or "network" or "gaming" or "services" or "power" or "cleanup" or "security-update" or "tools"
                && !_engine.Tweaks.Values.Any(t => t.UiCategory == item.Key))
            {
                continue;
            }
            NavList.Items.Add(_lang == "ru" ? item.Ru : item.En);
        }
    }

    private void NavList_SelectionChanged(object sender, SelectionChangedEventArgs e)
    {
        if (NavList.SelectedIndex < 0) return;
        var label = NavList.SelectedItem as string ?? "";
        _page = Nav.First(item => (_lang == "ru" ? item.Ru : item.En) == label).Key;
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
        if (_page == "about") { RenderAbout(); return; }
        if (_page == "presets") { RenderPresets(); return; }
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
            items = items.Where(t => ids.Contains(t.Id));
        }
        else
        {
            items = items.Where(t => t.UiCategory == _page);
        }

        if (!string.IsNullOrEmpty(_query))
        {
            items = items.Where(PassesFilter);
            var filters = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 8) };
            foreach (var (key, ru, en) in new[] { ("all", "Все", "All"), ("safe", "Безопасные", "Safe"), ("restart", "Нужна перезагрузка", "Needs reboot"), ("idle", "Ещё не применено", "Not applied") })
            {
                var btn = new Button { Content = _lang == "ru" ? ru : en, Margin = new Thickness(0, 0, 6, 0), Tag = key };
                btn.Click += (_, _) => { _filter = key; Render(); };
                filters.Children.Add(btn);
            }
            ContentPanel.Children.Add(filters);
        }
        else if (_page == "quick")
        {
            RenderQuick(items);
            return;
        }

        var list = items.OrderBy(t => t.Id).ToList();
        ContentPanel.Children.Add(new TextBlock
        {
            Text = $"{list.Count} · {(_lang == "ru" ? "твиков" : "tweaks")}",
            Foreground = (Brush)FindResource("StMuted"),
            Margin = new Thickness(0, 0, 0, 8),
        });
        if (list.Count == 0 && !string.IsNullOrEmpty(_query))
        {
            ContentPanel.Children.Add(new TextBlock { Text = _lang == "ru" ? "Ничего не найдено" : "Nothing found", Margin = new Thickness(0, 8, 0, 8) });
            var reset = new Button { Content = _lang == "ru" ? "Сбросить поиск" : "Reset search", HorizontalAlignment = HorizontalAlignment.Left };
            reset.Click += (_, _) => { SearchBox.Text = ""; };
            ContentPanel.Children.Add(reset);
            return;
        }
        foreach (var tweak in list)
        {
            ContentPanel.Children.Add(BuildRow(tweak));
        }
    }

    private bool PassesFilter(Tweak tweak) => _filter switch
    {
        "safe" => tweak.Risk == "safe",
        "restart" => tweak.RequiresRestart != "none",
        "idle" => _status.GetValueOrDefault(tweak.Id) != "applied",
        _ => true,
    };

    private void RenderQuick(IEnumerable<Tweak> items)
    {
        var all = items.ToList();
        var applied = all.Where(t => _status.GetValueOrDefault(t.Id) == "applied").ToList();
        var visible = _showApplied ? all : all.Where(t => _status.GetValueOrDefault(t.Id) != "applied").ToList();
        var show = new CheckBox { Content = (_lang == "ru" ? "Показать применённые (" : "Show applied (") + applied.Count + ")", IsChecked = _showApplied, Margin = new Thickness(0, 0, 0, 8) };
        show.Checked += (_, _) => { _showApplied = true; Render(); };
        show.Unchecked += (_, _) => { _showApplied = false; Render(); };
        ContentPanel.Children.Add(show);
        if (visible.Count == 0)
        {
            ContentPanel.Children.Add(new TextBlock { Text = _lang == "ru" ? "Все пункты быстрой настройки уже применены" : "Every quick-setup item is already applied", TextWrapping = TextWrapping.Wrap });
            return;
        }
        foreach (var tweak in visible)
        {
            var row = new DockPanel { Margin = new Thickness(0, 0, 0, 6) };
            var appliedNow = _status.GetValueOrDefault(tweak.Id) == "applied";
            var check = new CheckBox { IsChecked = _quickSelected.Contains(tweak.Id) && !appliedNow, IsEnabled = !appliedNow, VerticalAlignment = VerticalAlignment.Center };
            check.Checked += (_, _) => _quickSelected.Add(tweak.Id);
            check.Unchecked += (_, _) => _quickSelected.Remove(tweak.Id);
            DockPanel.SetDock(check, Dock.Left);
            row.Children.Add(check);
            row.Children.Add(new TextBlock { Text = tweak.Title.For(_lang), VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(8, 0, 0, 0) });
            ContentPanel.Children.Add(row);
        }
        var apply = new Button { Content = (_lang == "ru" ? "Применить выбранные (" : "Apply selected (") + _quickSelected.Count + ")", HorizontalAlignment = HorizontalAlignment.Left, Margin = new Thickness(0, 8, 0, 0), IsEnabled = _quickSelected.Count > 0 };
        apply.Click += (_, _) => ApplyMany(_quickSelected.ToList());
        ContentPanel.Children.Add(apply);
    }

    private bool Matches(Tweak tweak)
    {
        var blob = $"{tweak.Id} {tweak.Title.Ru} {tweak.Title.En} {tweak.Description.Ru} {tweak.Description.En} {tweak.Apply} {string.Join(' ', tweak.Tags)}";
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
        Grid.SetColumn(text, 0);
        grid.Children.Add(text);
        grid.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });

        FrameworkElement control;
        if (tweak.ControlType == "info")
        {
            control = new TextBlock { Text = _lang == "ru" ? "Справка" : "Info", VerticalAlignment = VerticalAlignment.Center, Foreground = (Brush)FindResource("StMuted") };
        }
        else if (tweak.ManualOnly || tweak.ControlType == "action" || !tweak.Reversible)
        {
            var btn = new Button { Content = tweak.ManualOnly ? (_lang == "ru" ? "Вручную" : "Manual") : (_lang == "ru" ? "Выполнить" : "Run"), MinWidth = 88 };
            btn.Click += (_, _) => ApplyTweak(tweak);
            control = btn;
        }
        else
        {
            var toggle = new ToggleSwitch { VerticalAlignment = VerticalAlignment.Center };
            _syncing = true;
            toggle.IsChecked = _status.GetValueOrDefault(tweak.Id) == "applied";
            _syncing = false;
            toggle.Checked += (_, _) => { if (!_syncing) ApplyTweak(tweak); };
            toggle.Unchecked += (_, _) => { if (!_syncing) UndoTweak(tweak); };
            control = toggle;
        }
        Grid.SetColumn(control, 1);
        grid.Children.Add(control);
        var help = new Button { Content = "?", Width = 24, Height = 24, Margin = new Thickness(6, 0, 0, 0), ToolTip = tweak.Description.For(_lang) };
        System.Windows.Automation.AutomationProperties.SetName(help, _lang == "ru" ? "Подробнее" : "Details");
        help.Click += (_, _) => Dialogs.Popover(help, tweak.Title.For(_lang), tweak.Description.For(_lang) + "\n\n" + tweak.Apply + "\n" + tweak.Risk + "\n" + (tweak.Reversible ? "" : (_lang == "ru" ? "Необратимо" : "Irreversible")));
        Grid.SetColumn(help, 2);
        grid.Children.Add(help);
        border.Child = grid;
        border.Focusable = true;
        return border;
    }

    private void ShowDetails(Tweak tweak)
    {
        Dialogs.Info(this, tweak.Title.For(_lang), tweak.Description.For(_lang) + "\n\n" + tweak.Apply + "\n" + tweak.Risk);
    }

    private bool ConfirmChange(Tweak tweak)
    {
        var body = (_lang == "ru" ? "Что изменится\nБыло → Станет\n" : "What will change\nWas → Will become\n")
            + tweak.Apply + "\n"
            + (_lang == "ru" ? "Риск: " : "Risk: ") + tweak.Risk + "\n"
            + (_lang == "ru" ? "Перезапуск: " : "Restart: ") + tweak.RequiresRestart
            + (tweak.Reversible ? "" : (_lang == "ru" ? "\nНеобратимо" : "\nIrreversible"));
        return Dialogs.Confirm(this, tweak.Title.For(_lang), body);
    }

    private void TryBrush(string key, string micaKey)
    {
        try
        {
            var found = TryFindResource(micaKey);
            if (found is Brush brush) Resources[key] = brush;
            else if (found is Color color) Resources[key] = new SolidColorBrush(color);
        }
        catch (Exception)
        {
            // Keep the fallback brush from the native dictionary.
        }
    }

    private void Window_PreviewKeyDown(object sender, System.Windows.Input.KeyEventArgs e)
    {
        if ((System.Windows.Input.Keyboard.Modifiers & System.Windows.Input.ModifierKeys.Control) != 0
            && (e.Key == System.Windows.Input.Key.F || e.Key == System.Windows.Input.Key.K))
        {
            SearchBox.Focus();
            e.Handled = true;
        }
        else if (e.Key == System.Windows.Input.Key.Escape)
        {
            SearchBox.Text = "";
            e.Handled = true;
        }
    }

    private void ApplyMany(List<string> ids)
    {
        var tweaks = ids.Where(id => _engine.Tweaks.ContainsKey(id)).Select(id => _engine.Tweaks[id]).ToList();
        var admin = tweaks.Where(t => t.RequiresAdmin).Select(t => t.Id).ToList();
        var user = tweaks.Where(t => !t.RequiresAdmin).ToList();
        if (admin.Count > 0)
        {
            var names = string.Join("\n", admin.Select(id => _engine.Tweaks[id].Title.For(_lang)));
            var commands = string.Join("\n", admin.Select(id => _engine.Tweaks[id].Apply));
            var body = (_lang == "ru"
                ? $"Нужны права администратора для {admin.Count} из {tweaks.Count} выбранных твиков. Они меняют системные параметры.\n\n"
                : $"Administrator rights are needed for {admin.Count} of {tweaks.Count} selected tweaks. They change system-wide settings.\n\n")
                + names + "\n\n" + commands;
            var choice = Dialogs.Ask(this, "SuperTweaker", body);
            if (choice == MessageBoxResult.Cancel) return;
            if (choice == MessageBoxResult.Yes)
            {
                try { App.ElevateHelper(admin, "apply"); }
                catch (Exception ex) { Dialogs.Info(this, "SuperTweaker", ex.Message); }
            }
        }
        foreach (var tweak in user) ApplyTweak(tweak);
        Render();
    }

    private async void ApplyTweak(Tweak tweak)
    {
        if (tweak.ManualOnly)
        {
            if (!ConfirmChange(tweak)) return;
        }
        if (!tweak.ManualOnly && !ConfirmChange(tweak)) return;
        if (tweak.RequiresAdmin && !_engine.IsAdministrator())
        {
            ApplyMany(new List<string> { tweak.Id });
            return;
        }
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
            result = await Task.Run(() => CoreClient.Run("apply", tweak.Id));
        }
        if (result.ExitCode != 0)
        {
            Dialogs.Info(this, _lang == "ru" ? "Ошибка" : "Error", result.Stderr);
        }
        else
        {
            _status[tweak.Id] = "applied";
        }
        Render();
    }

    private async void RefreshVisibleStatus()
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
        var visible = items.Where(t => t.ControlType != "info").Select(t => t.Id).ToList();
        var checkedCount = 0;
        for (var i = 0; i < visible.Count; i += 40)
        {
            var batch = visible.Skip(i).Take(40).ToList();
            Dictionary<string, string> found;
            try { found = await Task.Run(() => CoreClient.StatusMany(batch)); }
            catch (Exception ex)
            {
                Dialogs.Info(this, _lang == "ru" ? "Ядро не найдено / неверный ответ" : "Core missing or invalid response", ex.Message);
                return;
            }
            foreach (var pair in found) _status[pair.Key] = pair.Value;
            checkedCount += batch.Count;
            SubtitleText.Text = (_lang == "ru" ? "Проверено " : "Checked ") + checkedCount + " / " + visible.Count;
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
                var result = CoreClient.Run("restore", tweak.Id);
                if (result.ExitCode != 0)
                {
                    Dialogs.Info(this, _lang == "ru" ? "Ошибка" : "Error", result.Stderr);
                    return;
                }
            }
            _status[tweak.Id] = "idle";
        }
        catch (Exception ex)
        {
            Dialogs.Info(this, _lang == "ru" ? "Ошибка" : "Error", ex.Message);
        }
        Render();
    }

    private void RenderPresets()
    {
        foreach (var id in new[] { "video", "gaming", "streaming", "dev", "privacy", "battery", "audio" })
        {
            if (!_presets.TryGetValue(id, out var preset)) continue;
            var ids = preset.Tweaks.GetValueOrDefault("windows") ?? new List<string>();
            var panel = new StackPanel { Margin = new Thickness(0, 0, 0, 14) };
            panel.Children.Add(new TextBlock { Text = preset.Title.For(_lang), FontSize = 15, FontWeight = FontWeights.SemiBold, Foreground = (Brush)FindResource("StInk") });
            var appliedCount = ids.Count(tid => _status.GetValueOrDefault(tid) == "applied");
            panel.Children.Add(new TextBlock { Text = $"{preset.Summary.For(_lang)} · {ids.Count} · {appliedCount} {(_lang == "ru" ? "уже применено" : "already applied")}", FontSize = 12, Foreground = (Brush)FindResource("StMuted"), TextWrapping = TextWrapping.Wrap });
            var buttons = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 6, 0, 0) };
            var apply = new Button { Content = _lang == "ru" ? "Применить" : "Apply", Margin = new Thickness(0, 0, 8, 0) };
            apply.Click += (_, _) =>
            {
                var preview = string.Join("\n", ids.Select(tid => _engine.Tweaks.TryGetValue(tid, out var tw) ? tw.Apply : tid));
                if (Dialogs.Confirm(this, preset.Title.For(_lang) + (_lang == "ru" ? " — состав" : " — details"), preview))
                {
                    ApplyMany(ids.Where(tid => _status.GetValueOrDefault(tid) != "applied" && _engine.Tweaks.TryGetValue(tid, out var tw) && tw.Risk != "experimental").ToList());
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
        var dest = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SuperTweaker", $"supertweaker-{presetId}.ps1");
        Directory.CreateDirectory(Path.GetDirectoryName(dest)!);
        CoreClient.Export(ids, dest, "ps1");
        Dialogs.Info(this, _lang == "ru" ? "Скрипт записан" : "Script written", dest);
    }

    private void RenderAbout()
    {
        ContentPanel.Children.Add(new TextBlock { Text = "SuperTweaker", FontSize = 22, FontWeight = FontWeights.SemiBold, Foreground = (Brush)FindResource("StInk") });
        ContentPanel.Children.Add(new TextBlock { Text = (_lang == "ru" ? "Версия " : "Version ") + "5.0.0 · native", Margin = new Thickness(0, 4, 0, 12), Foreground = (Brush)FindResource("StMuted") });
        ContentPanel.Children.Add(new TextBlock { Text = Environment.OSVersion + " · " + System.Runtime.InteropServices.RuntimeInformation.OSArchitecture, Foreground = (Brush)FindResource("StMuted") });
        var copy = new Button { Content = _lang == "ru" ? "Копировать сведения о системе" : "Copy system info", HorizontalAlignment = HorizontalAlignment.Left, Margin = new Thickness(0, 6, 0, 8) };
        copy.Click += (_, _) => Clipboard.SetText($"SuperTweaker 5.0.0\n{Environment.OSVersion}\n{System.Runtime.InteropServices.RuntimeInformation.OSArchitecture}\nlang={_lang}");
        ContentPanel.Children.Add(copy);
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
        var mit = new Button { Content = _lang == "ru" ? "Текст лицензии MIT" : "MIT license text", HorizontalAlignment = HorizontalAlignment.Left, Margin = new Thickness(0, 8, 0, 0) };
        mit.Click += (_, _) => Dialogs.Info(this, "MIT", "MIT License\n\nPermission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the \"Software\"), to deal in the Software without restriction.");
        ContentPanel.Children.Add(mit);
        ContentPanel.Children.Add(new TextBlock { Text = _lang == "ru" ? "Проект" : "Project", FontWeight = FontWeights.SemiBold, Margin = new Thickness(0, 12, 0, 4) });
        ContentPanel.Children.Add(new TextBlock { Text = "github.com/TeamOfCats/SuperTweaker · MIT" });
        var report = new Button { Content = _lang == "ru" ? "Сообщить о проблеме" : "Report an issue", HorizontalAlignment = HorizontalAlignment.Left, Margin = new Thickness(0, 8, 0, 0) };
        report.Click += (_, _) => Process.Start(new ProcessStartInfo("https://github.com/TeamOfCats/SuperTweaker/issues") { UseShellExecute = true });
        ContentPanel.Children.Add(report);
        ContentPanel.Children.Add(new TextBlock { Text = _lang == "ru" ? "Нативное издание WPF" : "Native WPF edition", Margin = new Thickness(0, 8, 0, 0) });
        ContentPanel.Children.Add(new TextBlock { Text = _lang == "ru" ? "Используемые библиотеки" : "Libraries", FontWeight = FontWeights.SemiBold, Margin = new Thickness(0, 12, 0, 4) });
        ContentPanel.Children.Add(new TextBlock { Text = "MicaWPF · MIT\n.NET 8 · MIT" });
    }

    private void RenderSettings()
    {
        ContentPanel.Children.Add(new TextBlock { Text = _lang == "ru" ? "Язык" : "Language", FontWeight = FontWeights.SemiBold });
        var lang = new ComboBox { Width = 220, HorizontalAlignment = HorizontalAlignment.Left, Margin = new Thickness(0, 6, 0, 12) };
        var langCodes = new[] { "ru", "en", "be", "uk", "ka", "kk", "lt", "et", "pl", "mn", "zh-Hans" };
        var langNames = new[] { "Русский", "English", "Беларуская", "Українська", "ქართული", "Қазақша", "Lietuvių", "Eesti", "Polski", "Монгол", "简体中文" };
        foreach (var name in langNames) lang.Items.Add(name);
        lang.SelectedIndex = Math.Max(0, Array.IndexOf(langCodes, _lang));
        lang.SelectionChanged += (_, _) =>
        {
            if (lang.SelectedIndex >= 0)
            {
                _lang = langCodes[lang.SelectedIndex];
                SaveSettings();
                RebuildNav();
                NavList.SelectedIndex = Math.Max(0, Array.FindIndex(Nav, n => n.Key == "settings"));
            }
        };
        ContentPanel.Children.Add(lang);
        ContentPanel.Children.Add(new TextBlock { Text = _lang == "ru" ? "Режим" : "Mode", FontWeight = FontWeights.SemiBold });
        var mode = new ComboBox { Width = 220, HorizontalAlignment = HorizontalAlignment.Left, Margin = new Thickness(0, 6, 0, 12) };
        mode.Items.Add(_lang == "ru" ? "Простой" : "Simple");
        mode.Items.Add(_lang == "ru" ? "Эксперт" : "Expert");
        mode.SelectedIndex = _mode == "expert" ? 1 : 0;
        mode.SelectionChanged += (_, _) =>
        {
            _mode = mode.SelectedIndex == 1 ? "expert" : "simple";
            SaveSettings();
            Render();
        };
        ContentPanel.Children.Add(mode);
        ContentPanel.Children.Add(new TextBlock { Text = _lang == "ru" ? "Оформление" : "Appearance", FontWeight = FontWeights.SemiBold });
        var theme = new ComboBox { Width = 220, HorizontalAlignment = HorizontalAlignment.Left, Margin = new Thickness(0, 6, 0, 12) };
        var themeNames = _lang == "ru"
            ? new[] { "Нативный", "Компактный", "Контрастный" }
            : new[] { "Native", "Compact", "High contrast" };
        foreach (var name in themeNames) theme.Items.Add(name);
        theme.SelectedIndex = Array.IndexOf(new[] { "native", "compact", "contrast" }, _theme);
        theme.SelectionChanged += (_, _) =>
        {
            if (theme.SelectedIndex >= 0)
            {
                _theme = new[] { "native", "compact", "contrast" }[theme.SelectedIndex];
                SaveSettings();
                ApplyTheme();
                Render();
            }
        };
        ContentPanel.Children.Add(theme);
        ContentPanel.Children.Add(new TextBlock { Text = _lang == "ru" ? "Тема Windows" : "Windows theme", FontWeight = FontWeights.SemiBold });
        var scheme = new ComboBox { Width = 220, HorizontalAlignment = HorizontalAlignment.Left, Margin = new Thickness(0, 6, 0, 12) };
        scheme.Items.Add(_lang == "ru" ? "Системная" : "System");
        scheme.Items.Add(_lang == "ru" ? "Светлая" : "Light");
        scheme.Items.Add(_lang == "ru" ? "Тёмная" : "Dark");
        scheme.SelectedIndex = 0;
        scheme.SelectionChanged += (_, _) =>
        {
            var chosen = scheme.SelectedIndex switch
            {
                1 => MicaWPF.Core.Enums.WindowsTheme.Light,
                2 => MicaWPF.Core.Enums.WindowsTheme.Dark,
                _ => MicaWPF.Core.Helpers.WindowsThemeHelper.GetCurrentWindowsTheme(),
            };
            MicaWPF.Core.Services.MicaWPFServiceUtility.ThemeService.ChangeTheme(chosen);
            ApplyTheme();
        };
        ContentPanel.Children.Add(scheme);
        ContentPanel.Children.Add(new TextBlock { Text = "CLI: SuperTweaker.exe list | apply | revert | preset | export", Foreground = (Brush)FindResource("StMuted"), Margin = new Thickness(0, 8, 0, 0) });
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
        var baseline = Path.Combine(data, "baseline.json");
        ContentPanel.Children.Add(new TextBlock { Text = baseline, TextWrapping = TextWrapping.Wrap });
        if (File.Exists(baseline))
        {
            using var snap = JsonDocument.Parse(File.ReadAllText(baseline));
            var created = snap.RootElement.TryGetProperty("created", out var createdEl) ? createdEl.GetString() : "";
            ContentPanel.Children.Add(new TextBlock { Text = (_lang == "ru" ? "Дата: " : "Date: ") + created, Margin = new Thickness(0, 6, 0, 0) });
            if (snap.RootElement.TryGetProperty("tweaks", out var tweaksEl))
            {
                foreach (var row in tweaksEl.EnumerateObject())
                {
                    ContentPanel.Children.Add(new TextBlock { Text = row.Name, FontFamily = new FontFamily("Consolas") });
                }
            }
        }
        var restore = new Button { Content = _lang == "ru" ? "Восстановить" : "Restore", HorizontalAlignment = HorizontalAlignment.Left, Margin = new Thickness(0, 8, 0, 0) };
        restore.Click += (_, _) =>
        {
            var snapshotIds = new List<string>();
            if (File.Exists(baseline))
            {
                using var snap = JsonDocument.Parse(File.ReadAllText(baseline));
                if (snap.RootElement.TryGetProperty("tweaks", out var tweaksEl))
                {
                    snapshotIds.AddRange(tweaksEl.EnumerateObject().Select(row => row.Name));
                }
            }
            var applied = snapshotIds.Where(id => _engine.Tweaks.ContainsKey(id) && _engine.Tweaks[id].Reversible).Select(id => _engine.Tweaks[id]).ToList();
            var admin = applied.Where(tw => tw.RequiresAdmin && !_engine.IsAdministrator()).Select(tw => tw.Id).ToList();
            if (admin.Count > 0)
            {
                try { App.ElevateHelper(admin, "restore"); }
                catch (Exception ex) { Dialogs.Info(this, "SuperTweaker", ex.Message); }
            }
            foreach (var tweak in applied.Where(tw => !admin.Contains(tw.Id)))
            {
                UndoTweak(tweak);
            }
        };
        var delete = new Button { Content = _lang == "ru" ? "Удалить" : "Delete", HorizontalAlignment = HorizontalAlignment.Left, Margin = new Thickness(0, 8, 0, 0) };
        delete.Click += (_, _) =>
        {
            var protectedSnap = true;
            if (File.Exists(baseline))
            {
                using var doc = JsonDocument.Parse(File.ReadAllText(baseline));
                protectedSnap = !doc.RootElement.TryGetProperty("protected", out var flag) || flag.GetBoolean();
            }
            if (protectedSnap)
            {
                Dialogs.Info(this, "SuperTweaker", _lang == "ru" ? "Защищённый снимок нельзя удалить" : "The protected snapshot cannot be deleted");
                return;
            }
            File.Delete(baseline);
        };
        ContentPanel.Children.Add(restore);
        ContentPanel.Children.Add(delete);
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
            Dialogs.Info(this, "SuperTweaker", ex.Message);
        }
    }
}
