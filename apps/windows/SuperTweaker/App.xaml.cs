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

    [DllImport("kernel32.dll")]
    private static extern bool FreeConsole();

    protected override void OnStartup(StartupEventArgs e)
    {
        if (e.Args.Length >= 1 && e.Args[0] == "--helper")
        {
            try
            {
                var code = CoreClient.RunCli(e.Args);
                Shutdown(code);
            }
            catch (Exception)
            {
                Shutdown(1);
            }
            return;
        }

        if (WantsCli(e.Args))
        {
            if (!AttachConsole(-1))
            {
                AllocConsole();
            }
            var args = e.Args.Where(a => a != "--cli").ToArray();
            try
            {
                var code = CoreClient.RunCli(args);
                FreeConsole();
                Shutdown(code);
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine(ex.Message);
                Shutdown(1);
            }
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
        return first is "--cli" or "list" or "show" or "apply" or "revert" or "status" or "preset" or "export" or "version" or "help" or "--help" or "-h" or "--lang" or "--json";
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

    public static void ElevateHelper(IEnumerable<string> tweakIds, string op) =>
        CoreClient.ElevateHelper(tweakIds, op);
}
