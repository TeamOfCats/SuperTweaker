using System.Diagnostics;
using System.Text.Json;

namespace SuperTweaker.Core;

public static class CoreClient
{
    public static string FindBinary()
    {
        var names = new[] { "supertweaker.exe", "supertweaker" };
        var roots = new List<string>
        {
            AppContext.BaseDirectory,
            Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "..", "..", "core", "target", "release")),
            Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "..", "..", "core", "target", "debug")),
        };
        foreach (var root in roots)
        {
            foreach (var name in names)
            {
                var candidate = Path.Combine(root, name);
                if (File.Exists(candidate)) return candidate;
            }
        }
        var path = Environment.GetEnvironmentVariable("PATH") ?? "";
        foreach (var dir in path.Split(Path.PathSeparator))
        {
            foreach (var name in names)
            {
                var candidate = Path.Combine(dir, name);
                if (File.Exists(candidate)) return candidate;
            }
        }
        throw new FileNotFoundException("supertweaker core binary not found next to the app");
    }

    public static CommandResult Run(string op, string id, bool dryRun = false)
    {
        var args = new List<string> { "--json", "--os", "windows", op };
        if (dryRun) args.Add("--dry-run");
        args.Add(id);
        var batch = RunJson(args);
        return batch.Results.FirstOrDefault() ?? new CommandResult { TweakId = id, Op = op, ExitCode = 1, Stderr = "empty core response" };
    }

    public static Dictionary<string, string> StatusMany(IEnumerable<string> ids)
    {
        var list = ids.Distinct().ToList();
        var map = new Dictionary<string, string>(StringComparer.Ordinal);
        if (list.Count == 0) return map;
        var args = new List<string> { "--json", "--os", "windows", "status" };
        args.AddRange(list);
        var batch = RunJson(args);
        foreach (var result in batch.Results)
        {
            map[result.TweakId] = result.Status ?? (result.ExitCode == 0 ? "idle" : "unknown");
        }
        return map;
    }

    public static int RunCli(string[] args)
    {
        var psi = new ProcessStartInfo
        {
            FileName = FindBinary(),
            UseShellExecute = false,
        };
        foreach (var arg in args) psi.ArgumentList.Add(arg);
        using var proc = Process.Start(psi) ?? throw new InvalidOperationException("failed to start core");
        proc.WaitForExit();
        return proc.ExitCode;
    }

    public static void ElevateHelper(IEnumerable<string> ids, string op)
    {
        var psi = new ProcessStartInfo
        {
            FileName = FindBinary(),
            UseShellExecute = true,
            Verb = "runas",
        };
        psi.ArgumentList.Add("--helper");
        psi.ArgumentList.Add(op);
        psi.ArgumentList.Add(string.Join(",", ids));
        using var proc = Process.Start(psi) ?? throw new InvalidOperationException("elevation cancelled");
        proc.WaitForExit();
        if (proc.ExitCode != 0)
        {
            throw new InvalidOperationException($"elevated helper exited with {proc.ExitCode}");
        }
    }

    public static string Export(IEnumerable<string> ids, string dest, string shell = "ps1")
    {
        var args = new List<string> { "--os", "windows", "export", "--shell", shell, "--out", dest };
        args.AddRange(ids);
        var psi = new ProcessStartInfo
        {
            FileName = FindBinary(),
            UseShellExecute = false,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
        };
        foreach (var arg in args) psi.ArgumentList.Add(arg);
        using var proc = Process.Start(psi) ?? throw new InvalidOperationException("export failed");
        var stdout = proc.StandardOutput.ReadToEnd();
        var stderr = proc.StandardError.ReadToEnd();
        proc.WaitForExit();
        if (proc.ExitCode != 0) throw new InvalidOperationException(stderr);
        return stdout.Trim();
    }

    private static JsonBatch RunJson(List<string> args)
    {
        var psi = new ProcessStartInfo
        {
            FileName = FindBinary(),
            UseShellExecute = false,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
        };
        foreach (var arg in args) psi.ArgumentList.Add(arg);
        using var proc = Process.Start(psi) ?? throw new InvalidOperationException("failed to start core");
        var stdout = proc.StandardOutput.ReadToEnd();
        var stderr = proc.StandardError.ReadToEnd();
        proc.WaitForExit();
        if (string.IsNullOrWhiteSpace(stdout))
        {
            return new JsonBatch
            {
                Ok = false,
                Results = new List<CommandResult>
                {
                    new() { ExitCode = proc.ExitCode == 0 ? 1 : proc.ExitCode, Stderr = stderr },
                },
            };
        }
        return JsonSerializer.Deserialize<JsonBatch>(stdout) ?? new JsonBatch();
    }

    private sealed class JsonBatch
    {
        public bool Ok { get; set; }
        public List<CommandResult> Results { get; set; } = new();
    }
}
