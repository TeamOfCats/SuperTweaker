using System.Text.Json;

namespace SuperTweaker.Core;

public static class Cli
{
    public static int Run(Engine engine, string[] args, TextWriter stdout, TextWriter stderr)
    {
        if (args.Length == 0 || args[0] is "-h" or "--help" or "help")
        {
            stdout.WriteLine("SuperTweaker 3.1.0 CLI");
            stdout.WriteLine("  list [--query Q] [--category C]");
            stdout.WriteLine("  show <id>");
            stdout.WriteLine("  apply|revert|status <id>...");
            stdout.WriteLine("  apply|revert --dry-run <id>...");
            stdout.WriteLine("  preset list|apply|revert <name>");
            stdout.WriteLine("  export [--preset name] [--out file] [--shell ps1|bat] [id...]");
            stdout.WriteLine("  version");
            return 0;
        }

        var lang = "ru";
        var rest = args.ToList();
        if (rest.Count >= 2 && rest[0] == "--lang")
        {
            lang = rest[1];
            rest.RemoveRange(0, 2);
        }
        if (rest.Count == 0)
        {
            return Run(engine, Array.Empty<string>(), stdout, stderr);
        }

        try
        {
            return rest[0] switch
            {
                "version" => WriteVersion(stdout),
                "list" => List(engine, rest.Skip(1).ToArray(), lang, stdout),
                "show" => Show(engine, rest.Skip(1).ToArray(), stdout, stderr),
                "apply" => Mutate(engine, rest.Skip(1).ToArray(), "apply", stdout, stderr),
                "revert" => Mutate(engine, rest.Skip(1).ToArray(), "restore", stdout, stderr),
                "status" => Mutate(engine, rest.Skip(1).ToArray(), "status", stdout, stderr),
                "preset" => Preset(engine, rest.Skip(1).ToArray(), lang, stdout, stderr),
                "export" => Export(engine, rest.Skip(1).ToArray(), stdout, stderr),
                _ => Fail(stderr, "unknown command: " + rest[0]),
            };
        }
        catch (Exception ex)
        {
            stderr.WriteLine(ex.Message);
            return 1;
        }
    }

    private static int WriteVersion(TextWriter stdout)
    {
        stdout.WriteLine(ScriptExport.Version);
        return 0;
    }

    private static int List(Engine engine, string[] args, string lang, TextWriter stdout)
    {
        string? query = null;
        string? category = null;
        for (var i = 0; i < args.Length; i++)
        {
            if (args[i] is "--query" or "-q" && i + 1 < args.Length) query = args[++i];
            else if (args[i] is "--category" or "-c" && i + 1 < args.Length) category = args[++i];
        }
        foreach (var tweak in engine.Tweaks.Values.OrderBy(t => t.Id))
        {
            if (category != null && tweak.UiCategory != category) continue;
            var blob = $"{tweak.Id} {tweak.Title.For(lang)} {tweak.Description.For(lang)} {string.Join(' ', tweak.Tags)}";
            if (!string.IsNullOrWhiteSpace(query) && blob.IndexOf(query, StringComparison.OrdinalIgnoreCase) < 0) continue;
            stdout.WriteLine($"{tweak.Id}\t{tweak.Title.For(lang)}\t{tweak.UiCategory}\t{tweak.Risk}");
        }
        return 0;
    }

    private static int Show(Engine engine, string[] args, TextWriter stdout, TextWriter stderr)
    {
        if (args.Length < 1) return Fail(stderr, "show <id>");
        if (!engine.Tweaks.TryGetValue(args[0], out var tweak)) return Fail(stderr, "unknown tweak id");
        stdout.WriteLine(JsonSerializer.Serialize(tweak, new JsonSerializerOptions { WriteIndented = true }));
        return 0;
    }

    private static int Mutate(Engine engine, string[] args, string op, TextWriter stdout, TextWriter stderr)
    {
        var dry = args.Contains("--dry-run");
        var ids = args.Where(a => a != "--dry-run").ToArray();
        if (ids.Length == 0) return Fail(stderr, op + " <id>...");
        var rc = 0;
        foreach (var id in ids)
        {
            var result = engine.Apply(id, op, dry);
            stdout.WriteLine($"{(result.ExitCode == 0 ? "ok" : "fail")}\t{id}\t{result.ExitCode}\t{Trim(result.Stdout)}");
            if (result.ExitCode != 0)
            {
                if (!string.IsNullOrWhiteSpace(result.Stderr)) stderr.WriteLine(result.Stderr);
                rc = 1;
            }
        }
        return rc;
    }

    private static int Preset(Engine engine, string[] args, string lang, TextWriter stdout, TextWriter stderr)
    {
        if (args.Length == 0) return Fail(stderr, "preset list|apply|revert");
        var presets = engine.LoadPresets();
        var dry = false;
        var positional = new List<string>();
        foreach (var arg in args)
        {
            if (arg == "--dry-run") dry = true;
            else if (arg.StartsWith("-", StringComparison.Ordinal)) return Fail(stderr, "unknown flag: " + arg);
            else positional.Add(arg);
        }
        if (positional.Count == 0) return Fail(stderr, "preset list|apply|revert");
        if (positional[0] == "list")
        {
            if (positional.Count != 1) return Fail(stderr, "preset list");
            foreach (var (id, preset) in presets)
            {
                var ids = preset.Tweaks.GetValueOrDefault("windows") ?? new List<string>();
                stdout.WriteLine($"{id}\t{preset.Title.For(lang)}\t{ids.Count}");
            }
            return 0;
        }
        if (positional[0] is not ("apply" or "revert") || positional.Count != 2)
        {
            return Fail(stderr, "preset apply|revert <name>");
        }
        if (!presets.TryGetValue(positional[1], out var chosen)) return Fail(stderr, "unknown preset");
        var tweakIds = chosen.Tweaks.GetValueOrDefault("windows") ?? new List<string>();
        var op = positional[0] == "revert" ? "restore" : "apply";
        return Mutate(engine, tweakIds.Concat(dry ? new[] { "--dry-run" } : Array.Empty<string>()).ToArray(), op, stdout, stderr);
    }

    private static int Export(Engine engine, string[] args, TextWriter stdout, TextWriter stderr)
    {
        string? preset = null;
        string? output = null;
        var shell = "ps1";
        var ids = new List<string>();
        for (var i = 0; i < args.Length; i++)
        {
            if (args[i] == "--preset" && i + 1 < args.Length) preset = args[++i];
            else if (args[i] == "--out" && i + 1 < args.Length) output = args[++i];
            else if (args[i] == "--shell" && i + 1 < args.Length) shell = args[++i];
            else ids.Add(args[i]);
        }
        if (preset != null)
        {
            var presets = engine.LoadPresets();
            if (!presets.TryGetValue(preset, out var chosen)) return Fail(stderr, "unknown preset");
            ids.InsertRange(0, chosen.Tweaks.GetValueOrDefault("windows") ?? new List<string>());
        }
        ids = ids.Distinct(StringComparer.Ordinal).ToList();
        if (ids.Count == 0) return Fail(stderr, "nothing to export");
        var tweaks = new List<Tweak>();
        foreach (var id in ids)
        {
            if (!engine.Tweaks.TryGetValue(id, out var tweak)) return Fail(stderr, "unknown id " + id);
            tweaks.Add(tweak);
        }
        var text = ScriptExport.Render(tweaks, "windows", shell);
        output ??= Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SuperTweaker", shell is "bat" or "cmd" ? "supertweaker-export.bat" : "supertweaker-export.ps1");
        output = Path.GetFullPath(output);
        var folder = Path.GetDirectoryName(output);
        if (!string.IsNullOrEmpty(folder))
        {
            Directory.CreateDirectory(folder);
        }
        if (output.EndsWith(".ps1", StringComparison.OrdinalIgnoreCase))
        {
            File.WriteAllText(output, text.Replace("\r\n", "\n").Replace("\n", "\r\n"), new System.Text.UTF8Encoding(encoderShouldEmitUTF8Identifier: true));
        }
        else if (output.EndsWith(".bat", StringComparison.OrdinalIgnoreCase))
        {
            File.WriteAllText(output, text.Replace("\r\n", "\n").Replace("\n", "\r\n"));
        }
        else
        {
            File.WriteAllText(output, text.Replace("\r\n", "\n"));
        }
        stdout.WriteLine(output);
        return 0;
    }

    private static int Fail(TextWriter stderr, string message)
    {
        stderr.WriteLine(message);
        return 2;
    }

    private static string Trim(string value) => value.Replace('\n', ' ').Trim();
}
