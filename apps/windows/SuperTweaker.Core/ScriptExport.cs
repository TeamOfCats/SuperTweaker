using System.Text;

namespace SuperTweaker.Core;

public static class ScriptExport
{
    public const string Version = "3.1.0";

    public static string Render(IEnumerable<Tweak> tweaks, string osName, string shell)
    {
        var list = tweaks.ToList();
        return shell.ToLowerInvariant() switch
        {
            "ps1" or "powershell" => RenderPowerShell(list, osName),
            "bat" or "cmd" => RenderBat(list, osName),
            _ => RenderBash(list, osName),
        };
    }

    private static string RenderBash(List<Tweak> tweaks, string osName)
    {
        var sb = new StringBuilder();
        sb.AppendLine("#!/usr/bin/env bash");
        sb.AppendLine($"# SuperTweaker {Version} export for {osName}");
        sb.AppendLine("# Usage: ./supertweaker-export.sh apply|revert");
        sb.AppendLine("set -euo pipefail");
        sb.AppendLine("op=\"${1:-apply}\"");
        sb.AppendLine("if [[ \"$op\" != \"apply\" && \"$op\" != \"revert\" ]]; then");
        sb.AppendLine("  echo \"usage: $0 apply|revert\" >&2");
        sb.AppendLine("  exit 2");
        sb.AppendLine("fi");
        sb.AppendLine();
        foreach (var tweak in tweaks)
        {
            sb.AppendLine($"# {tweak.Id}: {tweak.Title.En}");
            if (tweak.Apply.StartsWith("supertweaker-", StringComparison.Ordinal))
            {
                sb.AppendLine($"echo \"skip engine-only tweak {tweak.Id}\" >&2");
                continue;
            }
            sb.AppendLine("if [[ \"$op\" == \"apply\" ]]; then");
            sb.AppendLine("  " + tweak.Apply);
            sb.AppendLine("else");
            sb.AppendLine("  " + (string.IsNullOrWhiteSpace(tweak.Undo) ? "true" : tweak.Undo));
            sb.AppendLine("fi");
            sb.AppendLine();
        }
        return sb.ToString();
    }

    private static string RenderPowerShell(List<Tweak> tweaks, string osName)
    {
        var sb = new StringBuilder();
        sb.AppendLine($"# SuperTweaker {Version} export for {osName}");
        sb.AppendLine("# Usage: powershell -File .\\supertweaker-export.ps1 [-Revert]");
        sb.AppendLine("param([switch]$Revert)");
        sb.AppendLine("$ErrorActionPreference = 'Stop'");
        sb.AppendLine();
        foreach (var tweak in tweaks)
        {
            sb.AppendLine($"# {tweak.Id}: {tweak.Title.En}");
            sb.AppendLine("if (-not $Revert) {");
            sb.AppendLine("  cmd.exe /c " + QuotePs(tweak.Apply));
            sb.AppendLine("} else {");
            sb.AppendLine("  cmd.exe /c " + QuotePs(string.IsNullOrWhiteSpace(tweak.Undo) ? "echo no-undo" : tweak.Undo));
            sb.AppendLine("}");
            sb.AppendLine();
        }
        return sb.ToString();
    }

    private static string RenderBat(List<Tweak> tweaks, string osName)
    {
        var sb = new StringBuilder();
        sb.AppendLine("@echo off");
        sb.AppendLine($"rem SuperTweaker {Version} export for {osName}");
        sb.AppendLine("rem Usage: supertweaker-export.bat apply|revert");
        sb.AppendLine("setlocal");
        sb.AppendLine("if \"%~1\"==\"\" goto :apply");
        sb.AppendLine("if /i \"%~1\"==\"apply\" goto :apply");
        sb.AppendLine("if /i \"%~1\"==\"revert\" goto :revert");
        sb.AppendLine("echo usage: %~nx0 apply^|revert");
        sb.AppendLine("exit /b 2");
        sb.AppendLine();
        sb.AppendLine(":apply");
        foreach (var tweak in tweaks)
        {
            sb.AppendLine($"rem {tweak.Id}");
            sb.AppendLine(tweak.Apply);
        }
        sb.AppendLine("exit /b %errorlevel%");
        sb.AppendLine();
        sb.AppendLine(":revert");
        foreach (var tweak in tweaks)
        {
            sb.AppendLine($"rem {tweak.Id}");
            sb.AppendLine(string.IsNullOrWhiteSpace(tweak.Undo) ? "rem no undo" : tweak.Undo);
        }
        sb.AppendLine("exit /b %errorlevel%");
        return sb.ToString();
    }

    private static string QuotePs(string value) => "'" + value.Replace("'", "''") + "'";
}
