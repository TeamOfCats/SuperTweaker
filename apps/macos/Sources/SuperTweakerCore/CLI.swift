import Foundation

public enum CLI {
    public static let version = "3.1.0"

    public static func wantsCLI(_ args: [String]) -> Bool {
        let cleaned = args.dropFirst().filter { $0 != "--cli" }
        guard let first = cleaned.first else { return args.contains("--cli") }
        return ["list", "show", "apply", "revert", "status", "preset", "export", "version", "help", "--help", "-h", "--lang"].contains(first)
    }

    public static func run(args: [String], catalog: URL) -> Int32 {
        var rest = Array(args.dropFirst().filter { $0 != "--cli" })
        var lang = "ru"
        if rest.count >= 2 && rest[0] == "--lang" {
            lang = rest[1]
            rest.removeFirst(2)
        }
        if rest.isEmpty || rest[0] == "help" || rest[0] == "--help" || rest[0] == "-h" {
            print("""
            SuperTweaker \(version) CLI
              list [--query Q] [--category C]
              show <id>
              apply|revert|status <id>...
              preset list|apply|revert <name>
              export [--preset name] [--out file] [--shell bash|zsh] [id...]
              apply|revert --dry-run <id>...
              version
            """)
            return 0
        }
        do {
            let engine = try Engine(catalogDir: catalog)
            switch rest[0] {
            case "version":
                print(version)
                return 0
            case "list":
                return list(engine: engine, args: Array(rest.dropFirst()), lang: lang)
            case "show":
                guard rest.count > 1, let tweak = engine.tweaks[rest[1]] else {
                    fputs("unknown tweak id\n", stderr)
                    return 2
                }
                let data = try JSONEncoder().encode(tweak)
                print(String(data: data, encoding: .utf8) ?? "")
                return 0
            case "apply":
                return mutate(engine: engine, args: Array(rest.dropFirst()), op: "apply")
            case "revert":
                return mutate(engine: engine, args: Array(rest.dropFirst()), op: "restore")
            case "status":
                return mutate(engine: engine, args: Array(rest.dropFirst()), op: "status")
            case "preset":
                return preset(engine: engine, args: Array(rest.dropFirst()), lang: lang)
            case "export":
                return export(engine: engine, args: Array(rest.dropFirst()))
            default:
                fputs("unknown command\n", stderr)
                return 2
            }
        } catch {
            fputs("\(error)\n", stderr)
            return 1
        }
    }

    private static func list(engine: Engine, args: [String], lang: String) -> Int32 {
        var query: String?
        var category: String?
        var i = 0
        while i < args.count {
            if (args[i] == "--query" || args[i] == "-q"), i + 1 < args.count { query = args[i + 1]; i += 2; continue }
            if (args[i] == "--category" || args[i] == "-c"), i + 1 < args.count { category = args[i + 1]; i += 2; continue }
            i += 1
        }
        for tweak in engine.tweaks.values.sorted(by: { $0.id < $1.id }) {
            if let category, tweak.ui_category != category { continue }
            let blob = "\(tweak.id) \(tweak.title.text(lang)) \(tweak.description.text(lang))"
            if let query, blob.range(of: query, options: .caseInsensitive) == nil { continue }
            print("\(tweak.id)\t\(tweak.title.text(lang))\t\(tweak.ui_category ?? "")\t\(tweak.risk)")
        }
        return 0
    }

    private static func mutate(engine: Engine, args: [String], op: String) -> Int32 {
        let dry = args.contains("--dry-run")
        let ids = args.filter { $0 != "--dry-run" }
        if ids.isEmpty {
            fputs("need tweak ids\n", stderr)
            return 2
        }
        var rc: Int32 = 0
        for id in ids {
            let result = engine.apply(id: id, op: op, dryRun: dry)
            print("\(result.exitCode == 0 ? "ok" : "fail")\t\(id)\t\(result.exitCode)\t\(result.stdout.replacingOccurrences(of: "\n", with: " "))")
            if result.exitCode != 0 {
                if !result.stderr.isEmpty { fputs(result.stderr + "\n", stderr) }
                rc = 1
            }
        }
        return rc
    }

    private static func preset(engine: Engine, args: [String], lang: String) -> Int32 {
        guard let presets = try? engine.loadPresets() else { return 1 }
        var dry = false
        var positional: [String] = []
        for arg in args {
            if arg == "--dry-run" { dry = true }
            else if arg.hasPrefix("-") {
                fputs("unknown flag: \(arg)\n", stderr)
                return 2
            } else {
                positional.append(arg)
            }
        }
        if positional.first == "list" {
            if positional.count != 1 {
                fputs("preset list\n", stderr)
                return 2
            }
            for (id, preset) in presets.sorted(by: { $0.key < $1.key }) {
                let ids = preset.tweaks["macos"] ?? []
                print("\(id)\t\(preset.title.text(lang))\t\(ids.count)")
            }
            return 0
        }
        guard positional.count == 2, positional[0] == "apply" || positional[0] == "revert", let chosen = presets[positional[1]] else {
            fputs("preset apply|revert <name>\n", stderr)
            return 2
        }
        let ids = chosen.tweaks["macos"] ?? []
        return mutate(engine: engine, args: ids + (dry ? ["--dry-run"] : []), op: positional[0] == "revert" ? "restore" : "apply")
    }

    private static func export(engine: Engine, args: [String]) -> Int32 {
        var preset: String?
        var output: String?
        var shell = "bash"
        var ids: [String] = []
        var i = 0
        while i < args.count {
            if args[i] == "--preset", i + 1 < args.count { preset = args[i + 1]; i += 2; continue }
            if args[i] == "--out", i + 1 < args.count { output = args[i + 1]; i += 2; continue }
            if args[i] == "--shell", i + 1 < args.count { shell = args[i + 1]; i += 2; continue }
            ids.append(args[i]); i += 1
        }
        if let preset {
            guard let presets = try? engine.loadPresets(), let chosen = presets[preset] else {
                fputs("unknown preset\n", stderr)
                return 2
            }
            ids = (chosen.tweaks["macos"] ?? []) + ids
        }
        var seen = Set<String>()
        ids = ids.filter { seen.insert($0).inserted }
        if ids.isEmpty {
            fputs("nothing to export\n", stderr)
            return 2
        }
        var lines = [
            "#!/usr/bin/env \(shell == "zsh" ? "zsh" : "bash")",
            "# SuperTweaker \(version) export for macos",
            "# Usage: ./supertweaker-export.sh apply|revert [--dry-run]",
            "# This script does not create a snapshot. Save current values before applying.",
            "set -uo pipefail",
            "op=\"apply\"",
            "dry=0",
            "for arg in \"$@\"; do",
            "  case \"$arg\" in",
            "    apply|revert) op=\"$arg\" ;;",
            "    --dry-run) dry=1 ;;",
            "    *) echo \"usage: $0 apply|revert [--dry-run]\" >&2; exit 2 ;;",
            "  esac",
            "done",
            "errors=0",
            "run_cmd() {",
            "  if [[ \"$dry\" == \"1\" ]]; then echo \"$1\"; return 0; fi",
            "  bash -lc \"$1\" || errors=$((errors + 1))",
            "}",
            "",
        ]
        let needsAdmin = ids.contains { engine.tweaks[$0]?.requires_admin == true }
        if needsAdmin {
            lines.append("if [[ \"$dry\" != \"1\" && \"${EUID}\" -ne 0 ]]; then echo \"Re-run as root: some selected tweaks need administrator rights.\" >&2; exit 1; fi")
        }
        lines.append("if [[ \"$op\" == \"apply\" ]]; then")
        for id in ids {
            guard let tweak = engine.tweaks[id] else {
                fputs("unknown id \(id)\n", stderr)
                return 2
            }
            lines.append("  # \(id): \(tweak.title.en)")
            lines.append("  run_cmd \(shellQuote(macExportCommand(tweak, apply: true)))")
        }
        lines.append("else")
        for id in ids.reversed() {
            guard let tweak = engine.tweaks[id] else { continue }
            if tweak.reversible == false {
                lines.append("  echo 'skip irreversible \(id)' >&2")
                continue
            }
            lines.append("  # \(id): \(tweak.title.en)")
            lines.append("  run_cmd \(shellQuote(macExportCommand(tweak, apply: false)))")
        }
        lines.append("fi")
        lines.append("echo \"Finished with $errors error(s).\"")
        lines.append("if [[ \"$errors\" -ne 0 ]]; then exit 1; fi")
        let dest = URL(fileURLWithPath: output ?? (NSHomeDirectory() + "/Library/Application Support/SuperTweaker/supertweaker-export.sh")).standardizedFileURL.path
        do {
            let folder = (dest as NSString).deletingLastPathComponent
            if !folder.isEmpty {
                try FileManager.default.createDirectory(atPath: folder, withIntermediateDirectories: true)
            }
            try (lines.joined(separator: "\n") + "\n").write(toFile: dest, atomically: true, encoding: .utf8)
            try FileManager.default.setAttributes([.posixPermissions: 0o755], ofItemAtPath: dest)
            print(dest)
            return 0
        } catch {
            fputs("\(error)\n", stderr)
            return 1
        }
    }

    private static func shellQuote(_ value: String) -> String {
        "'" + value.replacingOccurrences(of: "'", with: "'\\''") + "'"
    }

    private static func macExportCommand(_ tweak: Tweak, apply: Bool) -> String {
        let command = apply ? tweak.apply : tweak.undo
        if command == "supertweaker-hosts-apply" {
            return "grep -Fq '# >>> SuperTweaker v3 START' /etc/hosts || printf '\\n# >>> SuperTweaker v3 START\\n0.0.0.0 vortex.data.microsoft.com\\n0.0.0.0 settings-win.data.microsoft.com\\n# <<< SuperTweaker v3 END\\n' >> /etc/hosts"
        }
        if command == "supertweaker-hosts-undo" {
            return "awk 'BEGIN{skip=0} $0==\"# >>> SuperTweaker v3 START\"{skip=1; next} $0==\"# <<< SuperTweaker v3 END\"{skip=0; next} skip==0{print}' /etc/hosts > /tmp/supertweaker-hosts && cat /tmp/supertweaker-hosts > /etc/hosts"
        }
        if command == "supertweaker-baseline-restore" {
            return macBaselineRestore(tweak)
        }
        if command.hasPrefix("supertweaker-") {
            return "echo 'internal SuperTweaker command cannot be exported' >&2; false"
        }
        return command.isEmpty ? "true" : command
    }

    private static func macBaselineRestore(_ tweak: Tweak) -> String {
        let base = "$HOME/Library/Application Support/SuperTweaker/baseline.json"
        if tweak.id == "mac_terminal_unlimited_scrollback" {
            return "python3 -c \"import json,os; p=os.path.expanduser('~/Library/Application Support/SuperTweaker/baseline.json'); d=json.load(open(p)); v=str(d['tweaks']['mac_terminal_unlimited_scrollback']['stdout']).strip().splitlines()[-1]; import subprocess; subprocess.check_call(['/usr/libexec/PlistBuddy','-c', \\\"Set :'Window Settings':Basic:ScrollbackLines \\\"+v, os.path.expanduser('~/Library/Preferences/com.apple.Terminal.plist')])\""
        }
        let parts = tweak.apply.split(separator: " ").map(String.init)
        if parts.count >= 4 && parts[0] == "defaults" && parts[1] == "write" {
            let domain = parts[2]
            let key = parts[3]
            let flag = parts.count >= 5 && parts[4].hasPrefix("-") ? parts[4] : ""
            return "python3 -c \"import json,os,subprocess; p=os.path.expanduser('~/Library/Application Support/SuperTweaker/baseline.json'); d=json.load(open(p)); e=d['tweaks']['\(tweak.id)']; v=str(e.get('stdout','')).strip().splitlines(); v=v[-1] if v else ''; subprocess.check_call(['defaults','delete','\(domain)','\(key)'] if not e.get('existed') else ['defaults','write','\(domain)','\(key)'\(flag.isEmpty ? "" : ", '\(flag)'"), v])\""
        }
        _ = base
        return "echo 'baseline restore needs SuperTweaker baseline.json for \(tweak.id)' >&2; false"
    }
}
