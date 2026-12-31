using System.Text;

namespace SuperTweaker.Core;

public static class ScriptExport
{
    public const string Version = "3.1.0";
    private const string HostsStart = "# >>> SuperTweaker v3 START";
    private const string HostsEnd = "# <<< SuperTweaker v3 END";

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
        sb.Append("# SuperTweaker ").Append(Version).Append(" export for ").Append(osName).Append('\n');
        sb.Append("# Usage: ./supertweaker-export.sh apply|revert [--dry-run]\n");
        sb.Append("# This script does not create a snapshot.\n");
        sb.Append("set -uo pipefail\n");
        sb.Append("echo 'This export targets Windows commands and is not a Linux script.' >&2\n");
        sb.Append("exit 2\n");
        return sb.ToString().Replace("\r\n", "\n");
    }

    private static string RenderPowerShell(List<Tweak> tweaks, string osName)
    {
        var sb = new StringBuilder();
        if (tweaks.Any(t => t.RequiresAdmin))
        {
            sb.AppendLine("#Requires -RunAsAdministrator");
        }
        sb.AppendLine($"# SuperTweaker {Version} export for {osName}");
        sb.AppendLine("# Usage: powershell -File .\\supertweaker-export.ps1 [-Revert] [-DryRun]");
        sb.AppendLine("# This script does not create a snapshot. Run elevated when a tweak needs administrator rights.");
        sb.AppendLine("param([switch]$Revert, [switch]$DryRun)");
        sb.AppendLine("$ErrorActionPreference = 'Continue'");
        sb.AppendLine("$errors = 0");
        sb.AppendLine("function Invoke-St([string]$Command) {");
        sb.AppendLine("  if ($DryRun) { Write-Output $Command; return }");
        sb.AppendLine("  if ($Command -like 'powershell*') { Invoke-Expression $Command } else { cmd.exe /c $Command }");
        sb.AppendLine("  if ($LASTEXITCODE -ne 0) { $script:errors++ }");
        sb.AppendLine("}");
        sb.AppendLine("if (-not $Revert) {");
        foreach (var tweak in tweaks)
        {
            sb.AppendLine($"  # {tweak.Id}");
            sb.AppendLine("  Invoke-St " + PsQuote(ExportCommand(tweak, apply: true)));
        }
        sb.AppendLine("} else {");
        foreach (var tweak in tweaks.AsEnumerable().Reverse())
        {
            if (!tweak.Reversible)
            {
                sb.AppendLine($"  Write-Output 'skip irreversible {tweak.Id}'");
                continue;
            }
            sb.AppendLine($"  # {tweak.Id}");
            sb.AppendLine("  Invoke-St " + PsQuote(ExportCommand(tweak, apply: false)));
        }
        sb.AppendLine("}");
        sb.AppendLine("if (-not $DryRun) { Write-Output \"Finished with $errors error(s).\" }");
        sb.AppendLine("if ($errors -ne 0) { exit 1 }");
        return sb.ToString();
    }

    private static string RenderBat(List<Tweak> tweaks, string osName)
    {
        var sb = new StringBuilder();
        sb.AppendLine("@echo off");
        sb.AppendLine($"rem SuperTweaker {Version} export for {osName}");
        sb.AppendLine("rem Usage: supertweaker-export.bat apply|revert [--dry-run]");
        sb.AppendLine("rem This script does not create a snapshot. Run it as administrator when a tweak needs it.");
        sb.AppendLine("setlocal EnableDelayedExpansion");
        sb.AppendLine("set OP=apply");
        sb.AppendLine("set DRY=0");
        sb.AppendLine("set ERR=0");
        sb.AppendLine("if /i \"%~1\"==\"revert\" set OP=revert");
        sb.AppendLine("if /i \"%~1\"==\"--dry-run\" set DRY=1");
        sb.AppendLine("if /i \"%~2\"==\"--dry-run\" set DRY=1");
        sb.AppendLine("if /i \"%~2\"==\"revert\" set OP=revert");
        sb.AppendLine("net session >nul 2>&1");
        sb.AppendLine("if errorlevel 1 if \"%DRY%\"==\"0\" echo Warning: not running as administrator.");
        sb.AppendLine("if /i \"%OP%\"==\"apply\" (");
        foreach (var tweak in tweaks)
        {
            AppendBatCommand(sb, tweak.Id, EscapeCmdPercents(ExportCommand(tweak, apply: true)));
        }
        sb.AppendLine(") else (");
        foreach (var tweak in tweaks.AsEnumerable().Reverse())
        {
            if (!tweak.Reversible)
            {
                sb.AppendLine($"  rem skip irreversible {tweak.Id}");
                continue;
            }
            AppendBatCommand(sb, tweak.Id, EscapeCmdPercents(ExportCommand(tweak, apply: false)));
        }
        sb.AppendLine(")");
        sb.AppendLine("if \"%DRY%\"==\"0\" echo Finished with %ERR% error(s).");
        sb.AppendLine("if not \"%ERR%\"==\"0\" exit /b 1");
        sb.AppendLine("exit /b 0");
        return sb.ToString();
    }

    private static void AppendBatCommand(StringBuilder sb, string id, string command)
    {
        sb.AppendLine($"  rem {id}");
        sb.AppendLine("  if \"%DRY%\"==\"1\" (echo " + BatEcho(command) + ") else (");
        sb.AppendLine("    " + command);
        sb.AppendLine("    if errorlevel 1 set /a ERR+=1");
        sb.AppendLine("  )");
    }

    private static string ExportCommand(Tweak tweak, bool apply)
    {
        var command = apply ? tweak.Apply : tweak.Undo;
        if (command == "supertweaker-hosts-apply")
        {
            return "powershell -NoProfile -Command \"$p=Join-Path $env:SystemRoot 'System32\\drivers\\etc\\hosts'; $t=Get-Content -Raw $p; if ($t -notmatch 'SuperTweaker v3 START') { Add-Content $p \\\"`r`n" + HostsStart + "`r`n0.0.0.0 vortex.data.microsoft.com`r`n0.0.0.0 settings-win.data.microsoft.com`r`n" + HostsEnd + "\\\" }\"";
        }
        if (command == "supertweaker-hosts-undo")
        {
            return "powershell -NoProfile -Command \"$p=Join-Path $env:SystemRoot 'System32\\drivers\\etc\\hosts'; $lines=Get-Content $p; $skip=$false; $out=@(); foreach ($line in $lines) { if ($line.Trim() -eq '" + HostsStart + "') { $skip=$true; continue }; if ($line.Trim() -eq '" + HostsEnd + "') { $skip=$false; continue }; if (-not $skip) { $out += $line } }; Set-Content -Path $p -Value $out\"";
        }
        if (command == "supertweaker-baseline-restore")
        {
            return BaselineRestore(tweak);
        }
        return string.IsNullOrWhiteSpace(command) ? "rem missing" : command;
    }

    private static string BaselineRestore(Tweak tweak)
    {
        var basePath = "%LOCALAPPDATA%\\SuperTweaker\\baseline.json";
        if (tweak.Id == "win_perf_disable_ntfs_last_access")
        {
            return "powershell -NoProfile -Command \"$b=Get-Content -Raw '" + basePath + "' | ConvertFrom-Json; $s=[string]$b.tweaks.'" + tweak.Id + "'.stdout; $v=2; if ($s -match 'DisableLastAccess\\s*=\\s*(\\d+)') { $v=[int]$Matches[1] }; fsutil behavior set disablelastaccess $v\"";
        }
        if (tweak.Id == "win_perf_disable_8dot3_names")
        {
            return "powershell -NoProfile -Command \"$b=Get-Content -Raw '" + basePath + "' | ConvertFrom-Json; $s=[string]$b.tweaks.'" + tweak.Id + "'.stdout; $v=2; if ($s -match 'Disable8dot3\\s*=\\s*(\\d+)') { $v=[int]$Matches[1] }; fsutil behavior set disable8dot3 $v\"";
        }
        if (tweak.Id is "win_power_usb_selective_suspend_off" or "win_power_pci_aspm_off")
        {
            return "powershell -NoProfile -Command \"$b=Get-Content -Raw '" + basePath + "' | ConvertFrom-Json; $s=[string]$b.tweaks.'" + tweak.Id + "'.stdout; $ac=1; $dc=1; if ($s -match 'Current AC Power Setting Index:\\s*(0x[0-9a-fA-F]+|\\d+)') { $raw=$Matches[1]; $ac= if ($raw -like '0x*') { [Convert]::ToInt32($raw,16) } else { [int]$raw } }; if ($s -match 'Current DC Power Setting Index:\\s*(0x[0-9a-fA-F]+|\\d+)') { $raw=$Matches[1]; $dc= if ($raw -like '0x*') { [Convert]::ToInt32($raw,16) } else { [int]$raw } }; $cmd='" + tweak.Apply.Replace("'", "''") + "'; $cmd=$cmd.Replace(' 0 && powercfg /setdcvalueindex', (' ' + $ac + ' && powercfg /setdcvalueindex')).Replace(' 0 && powercfg /setactive', (' ' + $dc + ' && powercfg /setactive')); cmd.exe /c $cmd\"";
        }
        if (tweak.Id == "win_dwm_disable_flip_model_upgrade")
        {
            return "powershell -NoProfile -Command \"$b=Get-Content -Raw '" + basePath + "' | ConvertFrom-Json; $e=$b.tweaks.'" + tweak.Id + "'; if (-not $e.existed) { reg delete 'HKCU\\Software\\Microsoft\\DirectX\\UserGpuPreferences' /v DirectXUserGlobalSettings /f } else { $line=([string]$e.stdout -split \\\"`n\\\" | Where-Object { $_ -match 'DirectXUserGlobalSettings' } | Select-Object -Last 1); $v=($line -split 'REG_SZ',2)[1].Trim(); reg add 'HKCU\\Software\\Microsoft\\DirectX\\UserGpuPreferences' /v DirectXUserGlobalSettings /t REG_SZ /d $v /f }\"";
        }
        var registry = System.Text.RegularExpressions.Regex.Match(
            tweak.Apply,
            "reg add \"([^\"]+)\" /v \"([^\"]+)\" /t (REG_\\w+)");
        if (registry.Success)
        {
            var key = registry.Groups[1].Value.Replace("'", "''");
            var name = registry.Groups[2].Value.Replace("'", "''");
            return "powershell -NoProfile -Command \"$b=Get-Content -Raw '" + basePath + "' | ConvertFrom-Json; $e=$b.tweaks.'" + tweak.Id + "'; if (-not $e) { exit 1 }; if (-not $e.existed) { reg delete '" + key + "' /v " + name + " /f } else { $line=([string]$e.stdout -split \\\"`n\\\" | Where-Object { $_ -match '" + name + "' } | Select-Object -Last 1); $parts=($line -split '\\s+',3); reg add '" + key + "' /v '" + name + "' /t $parts[1] /d $parts[2] /f }\"";
        }
        return "echo baseline restore is not implemented for this tweak & exit /b 1";
    }

    public static string EscapeCmdPercents(string command)
    {
        var sb = new StringBuilder();
        for (var i = 0; i < command.Length; i++)
        {
            if (command[i] == '%')
            {
                sb.Append("%%");
                if (i + 1 < command.Length && command[i + 1] == '%') i++;
            }
            else sb.Append(command[i]);
        }
        return sb.ToString();
    }

    private static string PsQuote(string value) => "'" + value.Replace("'", "''") + "'";

    private static string BatEcho(string command) =>
        command.Replace("^", "^^").Replace("&", "^&").Replace("|", "^|").Replace("<", "^<").Replace(">", "^>");
}
