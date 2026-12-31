using SuperTweaker.Core;
using Xunit;

namespace SuperTweaker.Core.Tests;

public class EngineTests
{
    private static string CatalogDir()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir != null)
        {
            var candidate = Path.Combine(dir.FullName, "catalog");
            if (File.Exists(Path.Combine(candidate, "windows.json"))) return candidate;
            dir = dir.Parent;
        }
        throw new DirectoryNotFoundException("catalog");
    }

    private static Engine Create(out string data)
    {
        data = Path.Combine(Path.GetTempPath(), "supertweaker-tests-" + Guid.NewGuid().ToString("N"));
        return new Engine(CatalogDir(), data);
    }

    [Fact]
    public void DryRunDoesNotWriteBaseline()
    {
        var engine = Create(out var data);
        var result = engine.Apply("win_input_fast_keyboard_repeat", "apply", dryRun: true);
        Assert.Equal(0, result.ExitCode);
        Assert.False(File.Exists(Path.Combine(data, "baseline.json")));
    }

    [Fact]
    public void CorruptBaselineIsNotOverwritten()
    {
        var engine = Create(out var data);
        var baseline = Path.Combine(data, "baseline.json");
        File.WriteAllText(baseline, "{");
        var result = engine.Apply("win_input_fast_keyboard_repeat", "apply");
        Assert.NotEqual(0, result.ExitCode);
        Assert.Equal("{", File.ReadAllText(baseline));
    }

    [Fact]
    public void RunShellReadsLargeStdoutAndStderr()
    {
        var engine = Create(out _);
        var command = OperatingSystem.IsWindows()
            ? "powershell -NoProfile -Command \"$o='o'*70000; $e='e'*70000; [Console]::Out.Write($o); [Console]::Error.Write($e)\""
            : "python3 -c \"import sys; sys.stdout.write('o'*70000); sys.stderr.write('e'*70000)\"";
        var result = engine.RunShell(command);
        Assert.True(result.ExitCode == 0, result.Stderr);
        Assert.True(result.Stdout.Length == 70000, result.Stdout + " | " + result.Stderr);
        Assert.True(result.Stderr.Length == 70000, result.Stderr);
    }

    [Fact]
    public void RunShellTimeoutKillsHungCommand()
    {
        var engine = Create(out _);
        var command = OperatingSystem.IsWindows() ? "ping -n 20 127.0.0.1" : "sleep 20";
        var result = engine.RunShell(command, timeoutMs: 1000);
        Assert.Equal(124, result.ExitCode);
    }

    [Fact]
    public void ExportEscapesAndOmitsBaselineToken()
    {
        var engine = Create(out _);
        var tweak = engine.Tweaks["win_gaming_gpu_priority_high"];
        var ps1 = ScriptExport.Render(new[] { tweak }, "windows", "ps1");
        var bat = ScriptExport.Render(new[] { engine.Tweaks["win_ctx_take_ownership"] }, "windows", "bat");
        Assert.DoesNotContain("supertweaker-baseline-restore", ps1);
        Assert.Contains("%%1", bat);
        Assert.DoesNotContain("\"%1\"", bat.Replace("%%1", ""));
    }

    [Fact]
    public void BaselineRevertUsesSavedRegistryValue()
    {
        var engine = Create(out var data);
        var baseline = Path.Combine(data, "baseline.json");
        File.WriteAllText(baseline, """
            {"created":"now","protected":true,"tweaks":{"win_gaming_gpu_priority_high":{"existed":true,"stdout":"    GPU Priority    REG_DWORD    0x2\n","check":"reg query"}}}
            """);
        var result = engine.Apply("win_gaming_gpu_priority_high", "restore", dryRun: true);
        Assert.Equal(0, result.ExitCode);
        Assert.DoesNotContain("supertweaker-baseline-restore", result.Stdout);
        Assert.Contains("/d \"2\"", result.Stdout);
    }

    [Fact]
    public void PresetRejectsUnknownVerbAndAcceptsDryRunBeforeName()
    {
        var engine = Create(out _);
        var stdout = new StringWriter();
        var stderr = new StringWriter();
        Assert.Equal(2, Cli.Run(engine, new[] { "preset", "foo", "gaming" }, stdout, stderr));
        Assert.Equal(0, Cli.Run(engine, new[] { "preset", "apply", "--dry-run", "gaming" }, stdout, stderr));
    }

    [Fact]
    public void PowerIndexesParseHexWithoutEnglishLabels()
    {
        var stdout = "    Текущий индекс от сети: 0x00000000\n    Текущий индекс от батареи: 0x00000001\n";
        var parsed = Engine.ParsePowerIndexes(stdout);
        Assert.Equal(0, parsed.Ac);
        Assert.Equal(1, parsed.Dc);
    }
}
