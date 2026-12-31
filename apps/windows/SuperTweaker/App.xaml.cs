using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows;
using SuperTweaker.Core;

namespace SuperTweaker;

public partial class App : Application
{
    [DllImport("kernel32.dll")]
    private static extern bool AllocConsole();

    [DllImport("kernel32.dll")]
    private static extern bool AttachConsole(int dwProcessId);

    protected override void OnStartup(StartupEventArgs e)
    {
        if (e.Args.Length >= 3 && e.Args[0] == "--helper")
        {
            var catalog = FindCatalog(privileged: true);
            var engine = new Engine(catalog);
            var op = e.Args[1] is "apply" or "restore" or "status" ? e.Args[1] : e.Args[2];
            var ids = (e.Args[1] is "apply" or "restore" or "status" ? e.Args[2] : e.Args[1])
                .Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
            var failed = 0;
            foreach (var id in ids)
            {
                var result = engine.Apply(id, op);
                if (result.ExitCode != 0) failed++;
            }
            Shutdown(failed == 0 ? 0 : 1);
            return;
        }

        if (WantsCli(e.Args))
        {
            if (!AttachConsole(-1))
            {
                AllocConsole();
            }
            var catalog = FindCatalog();
            var engine = new Engine(catalog);
            var args = e.Args.Where(a => a != "--cli").ToArray();
            var code = Cli.Run(engine, args, Console.Out, Console.Error);
            Shutdown(code);
            return;
        }

        var window = new MainWindow();
        window.Show();
        base.OnStartup(e);
    }

    private static bool WantsCli(string[] args)
    {
        if (args.Length == 0) return false;
        var first = args[0] == "--cli" && args.Length > 1 ? args[1] : args[0];
        return first is "--cli" or "list" or "show" or "apply" or "revert" or "status" or "preset" or "export" or "version" or "help" or "--help" or "-h" or "--lang";
    }

    public static string FindCatalog(bool privileged = false)
    {
        var local = Path.Combine(AppContext.BaseDirectory, "catalog");
        if (File.Exists(Path.Combine(local, "windows.json")))
        {
            return local;
        }
        if (privileged)
        {
            return local;
        }
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir != null)
        {
            var candidate = Path.Combine(dir.FullName, "catalog");
            if (File.Exists(Path.Combine(candidate, "windows.json")))
            {
                return candidate;
            }
            dir = dir.Parent;
        }
        return local;
    }

    public static void ElevateHelper(string tweakId, string op) => ElevateHelper(new[] { tweakId }, op);

    public static void ElevateHelper(IEnumerable<string> tweakIds, string op)
    {
        var exe = Environment.ProcessPath ?? Process.GetCurrentProcess().MainModule?.FileName
            ?? throw new InvalidOperationException("process path missing");
        var psi = new ProcessStartInfo
        {
            FileName = exe,
            UseShellExecute = true,
            Verb = "runas",
        };
        psi.ArgumentList.Add("--helper");
        psi.ArgumentList.Add(op);
        psi.ArgumentList.Add(string.Join(",", tweakIds));
        using var proc = Process.Start(psi) ?? throw new InvalidOperationException("elevation cancelled");
        proc.WaitForExit();
        if (proc.ExitCode != 0)
        {
            throw new InvalidOperationException($"elevated helper exited with {proc.ExitCode}");
        }
    }
}
