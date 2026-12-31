using System.Diagnostics;
using System.Security.Principal;
using System.Text;
using System.Text.Json;

namespace SuperTweaker.Core;

public sealed class Engine
{
    public const string HostsStart = "# >>> SuperTweaker v3 START";
    public const string HostsEnd = "# <<< SuperTweaker v3 END";

    public static readonly string[] CriticalPackages =
    {
        "Microsoft.WindowsStore",
        "Microsoft.VCLibs",
        "Microsoft.UI.Xaml",
        "Microsoft.NET.Native",
        "Microsoft.DesktopAppInstaller",
        "Microsoft.SecHealthUI",
        "Microsoft.WindowsTerminal",
        "Microsoft.AAD.BrokerPlugin",
        "Microsoft.AccountsControl",
    };

    private readonly string _catalogDir;
    private readonly string _dataDir;
    private readonly Dictionary<string, Tweak> _tweaks;

    public Engine(string catalogDir, string? dataDir = null)
    {
        _catalogDir = catalogDir;
        _dataDir = dataDir ?? DefaultDataDir();
        Directory.CreateDirectory(_dataDir);
        Directory.CreateDirectory(Path.Combine(_dataDir, "logs"));
        var json = File.ReadAllText(Path.Combine(_catalogDir, "windows.json"));
        var list = JsonSerializer.Deserialize<List<Tweak>>(json) ?? new List<Tweak>();
        _tweaks = list.ToDictionary(t => t.Id, StringComparer.Ordinal);
    }

    public static string DefaultDataDir()
    {
        if (OperatingSystem.IsWindows() && IsAdministratorStatic())
        {
            return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData), "SuperTweaker");
        }
        return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SuperTweaker");
    }

    private static bool IsAdministratorStatic()
    {
        if (!OperatingSystem.IsWindows()) return false;
        using var identity = WindowsIdentity.GetCurrent();
        return new WindowsPrincipal(identity).IsInRole(WindowsBuiltInRole.Administrator);
    }

    public IReadOnlyDictionary<string, Tweak> Tweaks => _tweaks;

    public Dictionary<string, Preset> LoadPresets()
    {
        var json = File.ReadAllText(Path.Combine(_catalogDir, "presets.json"));
        return JsonSerializer.Deserialize<Dictionary<string, Preset>>(json) ?? new();
    }

    public bool IsAdministrator()
    {
        if (!OperatingSystem.IsWindows())
        {
            return false;
        }
        using var identity = WindowsIdentity.GetCurrent();
        return new WindowsPrincipal(identity).IsInRole(WindowsBuiltInRole.Administrator);
    }

    public void EnsureBaseline(IEnumerable<string> tweakIds)
    {
        var lockPath = Path.Combine(_dataDir, "baseline.lock");
        using var baselineLock = new FileStream(lockPath, FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None);
        var path = Path.Combine(_dataDir, "baseline.json");
        Dictionary<string, JsonElement>? existingTweaks = null;
        var created = DateTimeOffset.Now.ToString("o");
        if (File.Exists(path))
        {
            JsonDocument doc;
            try
            {
                doc = JsonDocument.Parse(File.ReadAllText(path));
            }
            catch (JsonException)
            {
                var corrupt = path + ".corrupt-" + DateTime.Now.ToString("yyyyMMddHHmmss");
                File.Copy(path, corrupt, overwrite: false);
                throw new InvalidOperationException("baseline.json is corrupt; copy saved to " + corrupt);
            }
            using (doc)
            {
                if (doc.RootElement.TryGetProperty("created", out var createdEl))
                {
                    created = createdEl.GetString() ?? created;
                }
                if (doc.RootElement.TryGetProperty("tweaks", out var tweaksEl) && tweaksEl.ValueKind == JsonValueKind.Object)
                {
                    existingTweaks = tweaksEl.EnumerateObject().ToDictionary(p => p.Name, p => p.Value.Clone());
                }
            }
        }
        var snapshot = new Dictionary<string, object?>
        {
            ["created"] = created,
            ["protected"] = true,
            ["tweaks"] = new Dictionary<string, object?>(),
        };
        var tweaks = (Dictionary<string, object?>)snapshot["tweaks"]!;
        if (existingTweaks != null)
        {
            foreach (var (id, value) in existingTweaks)
            {
                tweaks[id] = JsonSerializer.Deserialize<Dictionary<string, object?>>(value.GetRawText());
            }
        }
        var added = 0;
        foreach (var id in tweakIds)
        {
            if (tweaks.ContainsKey(id) || !_tweaks.TryGetValue(id, out var tweak))
            {
                continue;
            }
            var result = RunShell(tweak.Check);
            tweaks[id] = new Dictionary<string, object?>
            {
                ["existed"] = result.ExitCode == 0,
                ["stdout"] = result.Stdout,
                ["check"] = tweak.Check,
            };
            added++;
        }
        if (added == 0 && File.Exists(path))
        {
            return;
        }
        WriteAtomic(path, JsonSerializer.Serialize(snapshot, new JsonSerializerOptions { WriteIndented = true }));
        Log(new CommandResult { Op = "baseline", ExitCode = 0, Stdout = path });
        if (existingTweaks == null)
        {
            TryCreateRestorePoint();
        }
    }

    public CommandResult Apply(string tweakId, string op, bool dryRun = false)
    {
        if (!_tweaks.TryGetValue(tweakId, out var tweak))
        {
            var missing = new CommandResult { TweakId = tweakId, Op = op, ExitCode = 2, Stderr = "unknown tweak id" };
            Log(missing);
            return missing;
        }
        if (IsDeniedPackage(tweak))
        {
            var denied = new CommandResult { TweakId = tweakId, Op = op, ExitCode = 4, Stderr = "package is on the critical deny-list" };
            Log(denied);
            return denied;
        }
        if (op == "restore" && !tweak.Reversible)
        {
            var blocked = new CommandResult { TweakId = tweakId, Op = op, ExitCode = 4, Stderr = "tweak is not reversible" };
            Log(blocked);
            return blocked;
        }
        if (op == "apply" && !dryRun)
        {
            try
            {
                EnsureBaseline(new[] { tweakId });
            }
            catch (Exception ex)
            {
                var baselineFail = new CommandResult { TweakId = tweakId, Op = op, ExitCode = 1, Stderr = ex.Message, ExceptionType = ex.GetType().Name };
                Log(baselineFail);
                return baselineFail;
            }
        }
        try
        {
            var command = Resolve(tweak, op);
            if (dryRun)
            {
                var preview = new CommandResult { TweakId = tweakId, Op = op, ExitCode = 0, Stdout = command };
                Log(preview);
                return preview;
            }
            CommandResult result;
            if (command == "__hosts_apply__")
            {
                result = HostsApply();
            }
            else if (command == "__hosts_undo__")
            {
                result = HostsUndo();
            }
            else
            {
                result = RunShell(command);
            }
            result.TweakId = tweakId;
            result.Op = op;
            if (op == "apply" && result.ExitCode == 0 && !string.IsNullOrEmpty(tweak.CheckApplied))
            {
                var verify = RunShell(tweak.Check);
                if (!verify.Stdout.Contains(tweak.CheckApplied, StringComparison.OrdinalIgnoreCase))
                {
                    result.ExitCode = 3;
                    result.Stderr += " state did not match expected value";
                }
            }
            Log(result);
            return result;
        }
        catch (Exception ex)
        {
            var fail = new CommandResult
            {
                TweakId = tweakId,
                Op = op,
                ExitCode = 1,
                Stderr = ex.Message,
                ExceptionType = ex.GetType().Name,
            };
            Log(fail);
            return fail;
        }
    }

    private string Resolve(Tweak tweak, string op)
    {
        if (op == "status")
        {
            return tweak.Check;
        }
        var command = op == "restore" ? tweak.Undo : tweak.Apply;
        if (op == "restore" && command != "supertweaker-baseline-restore" && command != "supertweaker-hosts-undo")
        {
            var fromBaseline = RestoreRegistryFromBaseline(tweak);
            if (fromBaseline != null)
            {
                return fromBaseline;
            }
        }
        if (command == "supertweaker-hosts-apply")
        {
            return "__hosts_apply__";
        }
        if (command == "supertweaker-hosts-undo")
        {
            return "__hosts_undo__";
        }
        if (command == "supertweaker-baseline-restore")
        {
            return RestoreFromBaseline(tweak);
        }
        return command;
    }

    private string? RestoreRegistryFromBaseline(Tweak tweak)
    {
        var match = System.Text.RegularExpressions.Regex.Match(
            tweak.Apply,
            "reg add \"([^\"]+)\" /v \"([^\"]+)\" /t (REG_\\w+)");
        if (!match.Success)
        {
            return null;
        }
        var path = Path.Combine(_dataDir, "baseline.json");
        if (!File.Exists(path))
        {
            return null;
        }
        using var doc = JsonDocument.Parse(File.ReadAllText(path));
        if (!doc.RootElement.GetProperty("tweaks").TryGetProperty(tweak.Id, out var saved))
        {
            return null;
        }
        var key = match.Groups[1].Value;
        var name = match.Groups[2].Value;
        var type = match.Groups[3].Value;
        if (saved.TryGetProperty("existed", out var existed) && existed.ValueKind == JsonValueKind.False)
        {
            return $"reg delete \"{key}\" /v \"{name}\" /f";
        }
        var stdout = saved.TryGetProperty("stdout", out var stdoutEl) ? stdoutEl.GetString() ?? "" : "";
        foreach (var raw in stdout.Split('\n'))
        {
            var line = raw.Trim();
            if (!line.StartsWith(name, StringComparison.OrdinalIgnoreCase) || !line.Contains("REG_", StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }
            var parts = System.Text.RegularExpressions.Regex.Split(line, "\\s+");
            var typeIndex = Array.FindIndex(parts, part => part.StartsWith("REG_", StringComparison.OrdinalIgnoreCase));
            if (typeIndex < 1 || typeIndex + 1 >= parts.Length)
            {
                continue;
            }
            var savedType = parts[typeIndex];
            var savedValue = string.Join(" ", parts.Skip(typeIndex + 1));
            if (savedType.Equals("REG_DWORD", StringComparison.OrdinalIgnoreCase) && savedValue.StartsWith("0x", StringComparison.OrdinalIgnoreCase)
                && uint.TryParse(savedValue[2..], System.Globalization.NumberStyles.HexNumber, null, out var number))
            {
                savedValue = number.ToString();
            }
            return $"reg add \"{key}\" /v \"{name}\" /t {savedType} /d \"{savedValue.Replace("\"", "")}\" /f";
        }
        return null;
    }

    private string RestoreFromBaseline(Tweak tweak)
    {
        var path = Path.Combine(_dataDir, "baseline.json");
        if (!File.Exists(path))
        {
            throw new InvalidOperationException("baseline missing");
        }
        using var doc = JsonDocument.Parse(File.ReadAllText(path));
        if (!doc.RootElement.GetProperty("tweaks").TryGetProperty(tweak.Id, out var saved))
        {
            throw new InvalidOperationException("baseline entry missing");
        }
        var stdout = saved.GetProperty("stdout").GetString() ?? "";
        if (tweak.Id == "win_perf_disable_ntfs_last_access")
        {
            var value = ParseFsutil(stdout, fallback: 2);
            return $"fsutil behavior set disablelastaccess {value}";
        }
        if (tweak.Id == "win_perf_disable_8dot3_names")
        {
            var value = ParseFsutil(stdout, fallback: 2);
            return $"fsutil behavior set disable8dot3 {value}";
        }
        if (tweak.Id is "win_power_usb_selective_suspend_off" or "win_power_pci_aspm_off")
        {
            var (ac, dc) = ParsePowerIndexes(stdout);
            return tweak.Apply
                .Replace(" 0 && powercfg /setdcvalueindex", $" {ac} && powercfg /setdcvalueindex", StringComparison.Ordinal)
                .Replace(" 0 && powercfg /setactive", $" {dc} && powercfg /setactive", StringComparison.Ordinal);
        }
        if (tweak.Id == "win_svchost_raise_split_threshold")
        {
            if (saved.TryGetProperty("existed", out var existedFlag) && existedFlag.ValueKind == JsonValueKind.False)
            {
                return "reg delete \"HKLM\\SYSTEM\\CurrentControlSet\\Control\" /v SvcHostSplitThresholdInKB /f";
            }
            var value = 3670016;
            foreach (var token in stdout.Split(new[] { ' ', '\t', '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries))
            {
                if (token.StartsWith("0x", StringComparison.OrdinalIgnoreCase)
                    && int.TryParse(token[2..], System.Globalization.NumberStyles.HexNumber, null, out var hex))
                {
                    value = hex;
                }
                else if (int.TryParse(token, out var parsed) && parsed > 0)
                {
                    value = parsed;
                }
            }
            return $"reg add \"HKLM\\SYSTEM\\CurrentControlSet\\Control\" /v SvcHostSplitThresholdInKB /t REG_DWORD /d {value} /f";
        }
        if (tweak.Id == "win_dwm_disable_flip_model_upgrade")
        {
            if (saved.TryGetProperty("existed", out var existedFlag) && existedFlag.ValueKind == JsonValueKind.False)
            {
                return "reg delete \"HKCU\\Software\\Microsoft\\DirectX\\UserGpuPreferences\" /v DirectXUserGlobalSettings /f";
            }
            var previous = stdout.Split('\n').Select(line => line.Trim()).LastOrDefault(line => line.Contains("DirectXUserGlobalSettings", StringComparison.OrdinalIgnoreCase)) ?? "";
            var value = previous.Contains("REG_SZ", StringComparison.OrdinalIgnoreCase)
                ? previous.Split("REG_SZ", 2, StringSplitOptions.None)[1].Trim()
                : "";
            if (string.IsNullOrWhiteSpace(value))
            {
                return "reg delete \"HKCU\\Software\\Microsoft\\DirectX\\UserGpuPreferences\" /v DirectXUserGlobalSettings /f";
            }
            return $"reg add \"HKCU\\Software\\Microsoft\\DirectX\\UserGpuPreferences\" /v DirectXUserGlobalSettings /t REG_SZ /d \"{value.Replace("\"", "")}\" /f";
        }
        if (tweak.Undo == "supertweaker-baseline-restore")
        {
            var registry = RestoreRegistryFromBaseline(tweak);
            if (registry != null)
            {
                return registry;
            }
            throw new InvalidOperationException("baseline restore is not implemented for this tweak");
        }
        return tweak.Undo;
    }

    public static (int Ac, int Dc) ParsePowerIndexes(string stdout, int fallback = 1)
    {
        var hex = System.Text.RegularExpressions.Regex.Matches(stdout, @"0x[0-9a-fA-F]+")
            .Select(match => Convert.ToInt32(match.Value, 16))
            .ToList();
        if (hex.Count >= 2)
        {
            return (hex[^2], hex[^1]);
        }
        return (ParsePowerIndex(stdout, "Current AC Power Setting Index", fallback), ParsePowerIndex(stdout, "Current DC Power Setting Index", fallback));
    }

    private static int ParsePowerIndex(string stdout, string label, int fallback)
    {
        foreach (var line in stdout.Split('\n'))
        {
            if (!line.Contains(label, StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }
            var token = line.Split(':', 2).Last().Trim();
            if (token.StartsWith("0x", StringComparison.OrdinalIgnoreCase)
                && int.TryParse(token[2..], System.Globalization.NumberStyles.HexNumber, null, out var hex))
            {
                return hex;
            }
            if (int.TryParse(token, out var value))
            {
                return value;
            }
        }
        return fallback;
    }

    private static int ParseFsutil(string stdout, int fallback)
    {
        foreach (var token in stdout.Split(new[] { ' ', '\t', '\r', '\n', '=', ':' }, StringSplitOptions.RemoveEmptyEntries))
        {
            if (int.TryParse(token, out var value) && value is >= 0 and <= 3)
            {
                return value;
            }
        }
        return fallback;
    }

    private bool IsDeniedPackage(Tweak tweak)
    {
        if (!tweak.Apply.Contains("Remove-Appx", StringComparison.OrdinalIgnoreCase))
        {
            return false;
        }
        return CriticalPackages.Any(p => tweak.Apply.Contains(p, StringComparison.OrdinalIgnoreCase));
    }

    public CommandResult HostsApply()
    {
        return EditHosts(add: true);
    }

    public CommandResult HostsUndo()
    {
        return EditHosts(add: false);
    }

    private CommandResult EditHosts(bool add)
    {
        var hosts = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System), "drivers", "etc", "hosts");
        if (!OperatingSystem.IsWindows())
        {
            hosts = Environment.GetEnvironmentVariable("SUPERTWEAKER_HOSTS") ?? hosts;
        }
        var original = File.Exists(hosts) ? File.ReadAllText(hosts) : "";
        var newline = original.Contains("\r\n") ? "\r\n" : "\n";
        var lines = original.Replace("\r\n", "\n").Split('\n').ToList();
        if (lines.Count > 0 && lines[^1] == "")
        {
            lines.RemoveAt(lines.Count - 1);
        }
        var starts = lines.Select((line, i) => (line, i)).Where(x => x.line.Trim() == HostsStart).Select(x => x.i).ToList();
        var ends = lines.Select((line, i) => (line, i)).Where(x => x.line.Trim() == HostsEnd).Select(x => x.i).ToList();
        if (starts.Count > 1 || ends.Count > 1 || (starts.Count == 1) != (ends.Count == 1) || (starts.Count == 1 && starts[0] >= ends[0]))
        {
            return new CommandResult { ExitCode = 1, Stderr = "hosts markers are damaged or duplicated" };
        }
        if (starts.Count == 1)
        {
            lines.RemoveRange(starts[0], ends[0] - starts[0] + 1);
        }
        if (add)
        {
            lines.Add(HostsStart);
            lines.Add("0.0.0.0 vortex.data.microsoft.com");
            lines.Add("0.0.0.0 settings-win.data.microsoft.com");
            lines.Add(HostsEnd);
        }
        var backup = hosts + $".supertweaker-{DateTime.Now:yyyyMMddHHmmss}-{Guid.NewGuid():N}.bak";
        if (File.Exists(hosts))
        {
            File.Copy(hosts, backup, overwrite: false);
        }
        var tmp = hosts + "." + Guid.NewGuid().ToString("N") + ".tmp";
        File.WriteAllText(tmp, string.Join(newline, lines) + newline, new UTF8Encoding(false));
        File.Move(tmp, hosts, overwrite: true);
        var ipconfig = OperatingSystem.IsWindows()
            ? Path.Combine(Environment.SystemDirectory, "ipconfig.exe")
            : "ipconfig";
        RunShell(ipconfig + " /flushdns");
        return new CommandResult { ExitCode = 0, Stdout = add ? "hosts block applied" : "hosts block removed" };
    }

    private void TryCreateRestorePoint()
    {
        if (!OperatingSystem.IsWindows())
        {
            return;
        }
        var result = RunShell("powershell -NoProfile -Command \"Checkpoint-Computer -Description 'SuperTweaker v3 before changes' -RestorePointType MODIFY_SETTINGS\"");
        Log(result);
    }

    public CommandResult RunShell(string command, int timeoutMs = 60000)
    {
        try
        {
            var psi = new ProcessStartInfo
            {
                FileName = OperatingSystem.IsWindows() ? Path.Combine(Environment.SystemDirectory, "cmd.exe") : "/bin/bash",
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                UseShellExecute = false,
                CreateNoWindow = true,
            };
            if (OperatingSystem.IsWindows())
            {
                // cmd.exe needs the raw /c string. ArgumentList quoting breaks catalog commands that contain quotes.
                psi.Arguments = "/c " + command;
            }
            else
            {
                psi.ArgumentList.Add("-c");
                psi.ArgumentList.Add(command);
            }
            using var proc = Process.Start(psi) ?? throw new InvalidOperationException("process failed to start");
            var stdoutTask = proc.StandardOutput.ReadToEndAsync();
            var stderrTask = proc.StandardError.ReadToEndAsync();
            if (!proc.WaitForExit(timeoutMs))
            {
                try { proc.Kill(entireProcessTree: true); } catch (InvalidOperationException) { }
                proc.WaitForExit(5000);
                return new CommandResult
                {
                    ExitCode = 124,
                    Stdout = stdoutTask.IsCompleted ? stdoutTask.Result : "",
                    Stderr = "timeout",
                };
            }
            Task.WaitAll(stdoutTask, stderrTask);
            return new CommandResult
            {
                ExitCode = proc.ExitCode,
                Stdout = stdoutTask.Result,
                Stderr = stderrTask.Result,
            };
        }
        catch (Exception ex)
        {
            return new CommandResult { ExitCode = 1, Stderr = ex.Message, ExceptionType = ex.GetType().Name };
        }
    }

    private void Log(CommandResult result)
    {
        var path = Path.Combine(_dataDir, "logs", "execution.jsonl");
        File.AppendAllText(path, JsonSerializer.Serialize(result) + Environment.NewLine);
    }

    internal static void WriteAtomic(string path, string contents)
    {
        var tmp = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
        File.WriteAllText(tmp, contents);
        File.Move(tmp, path, overwrite: true);
    }

}
