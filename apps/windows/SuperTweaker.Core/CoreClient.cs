using System.Diagnostics;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace SuperTweaker.Core;

public static class CoreClient
{
    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNameCaseInsensitive = true,
    };

    public static string FindBinary()
    {
        // Windows paths are case-insensitive, so "supertweaker.exe" is the GUI
        // "SuperTweaker.exe". The packaged core must use a different file name.
        var besideApp = Path.Combine(AppContext.BaseDirectory, "supertweaker-core.exe");
        if (File.Exists(besideApp)) return Path.GetFullPath(besideApp);
        var names = new[] { "supertweaker-core.exe", "supertweaker.exe", "supertweaker" };
        for (var dir = new DirectoryInfo(AppContext.BaseDirectory); dir != null; dir = dir.Parent)
        {
            foreach (var folder in new[] { "release", "debug" })
            {
                foreach (var name in names)
                {
                    var candidate = Path.GetFullPath(Path.Combine(dir.FullName, "core", "target", folder, name));
                    if (File.Exists(candidate)) return candidate;
                }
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

    public static HelperResponse ElevateHelper(IEnumerable<string> ids, string op)
    {
        if (op is not ("apply" or "restore" or "status"))
        {
            throw new InvalidOperationException("invalid helper op");
        }
        var outPath = Path.Combine(Path.GetTempPath(), $"supertweaker-helper-{Guid.NewGuid():N}.json");
        var psi = new ProcessStartInfo
        {
            FileName = FindBinary(),
            UseShellExecute = true,
            Verb = "runas",
            WindowStyle = ProcessWindowStyle.Hidden,
        };
        psi.ArgumentList.Add("--helper");
        psi.ArgumentList.Add(op);
        psi.ArgumentList.Add(string.Join(",", ids));
        psi.ArgumentList.Add("--catalog-hash");
        psi.ArgumentList.Add(CatalogHash());
        psi.ArgumentList.Add("--out");
        psi.ArgumentList.Add(outPath);
        using var proc = Process.Start(psi) ?? throw new InvalidOperationException("elevation cancelled");
        proc.WaitForExit();
        try
        {
            if (File.Exists(outPath))
            {
                var text = File.ReadAllText(outPath);
                var parsed = JsonSerializer.Deserialize<HelperResponse>(text, JsonOptions);
                if (parsed != null) return parsed;
            }
        }
        finally
        {
            try { File.Delete(outPath); } catch { /* best effort */ }
        }
        if (proc.ExitCode != 0)
        {
            throw new InvalidOperationException($"elevated helper exited with {proc.ExitCode}");
        }
        return new HelperResponse { ExitCode = proc.ExitCode };
    }

    public static string CatalogHash()
    {
        var (code, stdout, stderr) = RunProcess(new List<string> { "--os", "windows", "catalog-hash" });
        if (code != 0) throw new InvalidOperationException(string.IsNullOrWhiteSpace(stderr) ? "catalog-hash failed" : stderr);
        return stdout.Trim();
    }

    public static string Export(IEnumerable<string> ids, string dest, string shell = "ps1")
    {
        var args = new List<string> { "--os", "windows", "export", "--shell", shell, "--out", dest };
        args.AddRange(ids);
        var (code, stdout, stderr) = RunProcess(args);
        if (code != 0) throw new InvalidOperationException(stderr);
        return stdout.Trim();
    }

    private static JsonBatch RunJson(List<string> args)
    {
        var (code, stdout, stderr) = RunProcess(args);
        if (string.IsNullOrWhiteSpace(stdout))
        {
            return new JsonBatch
            {
                Ok = false,
                Results = new List<CommandResult>
                {
                    new() { ExitCode = code == 0 ? 1 : code, Stderr = string.IsNullOrWhiteSpace(stderr) ? "empty core response" : stderr },
                },
            };
        }
        return JsonSerializer.Deserialize<JsonBatch>(stdout, JsonOptions) ?? new JsonBatch();
    }

    private static (int Code, string Stdout, string Stderr) RunProcess(List<string> args)
    {
        var psi = new ProcessStartInfo
        {
            FileName = FindBinary(),
            UseShellExecute = false,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            CreateNoWindow = true,
        };
        foreach (var arg in args) psi.ArgumentList.Add(arg);
        psi.Environment["SUPERTWEAKER_ALLOW_MANUAL"] = "1";
        using var proc = Process.Start(psi) ?? throw new InvalidOperationException("failed to start core");
        var stdoutTask = proc.StandardOutput.ReadToEndAsync();
        var stderrTask = proc.StandardError.ReadToEndAsync();
        if (!proc.WaitForExit(120_000))
        {
            try { proc.Kill(entireProcessTree: true); } catch { /* ignore */ }
            throw new TimeoutException("core timed out");
        }
        return (proc.ExitCode, stdoutTask.GetAwaiter().GetResult(), stderrTask.GetAwaiter().GetResult());
    }

    private sealed class JsonBatch
    {
        [JsonPropertyName("ok")] public bool Ok { get; set; }
        [JsonPropertyName("results")] public List<CommandResult> Results { get; set; } = new();
    }
}

public sealed class HelperResponse
{
    [JsonPropertyName("exitCode")] public int ExitCode { get; set; }
    [JsonPropertyName("results")] public List<CommandResult> Results { get; set; } = new();
    [JsonPropertyName("stderr")] public string? Stderr { get; set; }
}
