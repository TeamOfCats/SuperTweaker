import Foundation

enum CLI {
    static let version = "3.1.0"

    static func wantsCLI(_ args: [String]) -> Bool {
        let cleaned = args.dropFirst().filter { $0 != "--cli" }
        guard let first = cleaned.first else { return args.contains("--cli") }
        return ["list", "show", "apply", "revert", "status", "preset", "export", "version", "help", "--help", "-h", "--lang"].contains(first)
    }

    static func run(args: [String], catalog: URL) -> Int32 {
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
        if args.first == "list" {
            for (id, preset) in presets.sorted(by: { $0.key < $1.key }) {
                let ids = preset.tweaks["macos"] ?? []
                print("\(id)\t\(preset.title.text(lang))\t\(ids.count)")
            }
            return 0
        }
        guard args.count >= 2, let chosen = presets[args[1]] else {
            fputs("unknown preset\n", stderr)
            return 2
        }
        let ids = chosen.tweaks["macos"] ?? []
        let dry = args.contains("--dry-run")
        return mutate(engine: engine, args: ids + (dry ? ["--dry-run"] : []), op: args[0] == "revert" ? "restore" : "apply")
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
            "# Usage: ./supertweaker-export.sh apply|revert",
            "set -euo pipefail",
            "op=\"${1:-apply}\"",
            "if [[ \"$op\" != \"apply\" && \"$op\" != \"revert\" ]]; then",
            "  echo \"usage: $0 apply|revert\" >&2",
            "  exit 2",
            "fi",
            "",
        ]
        for id in ids {
            guard let tweak = engine.tweaks[id] else {
                fputs("unknown id \(id)\n", stderr)
                return 2
            }
            lines.append("# \(id): \(tweak.title.en)")
            if tweak.apply.hasPrefix("supertweaker-") {
                lines.append("echo \"skip engine-only tweak \(id)\" >&2")
                continue
            }
            lines.append("if [[ \"$op\" == \"apply\" ]]; then")
            lines.append("  \(tweak.apply)")
            lines.append("else")
            lines.append("  \(tweak.undo.isEmpty ? "true" : tweak.undo)")
            lines.append("fi")
            lines.append("")
        }
        let dest = output ?? (NSHomeDirectory() + "/Library/Application Support/SuperTweaker/supertweaker-export.sh")
        do {
            try FileManager.default.createDirectory(atPath: (dest as NSString).deletingLastPathComponent, withIntermediateDirectories: true)
            try (lines.joined(separator: "\n") + "\n").write(toFile: dest, atomically: true, encoding: .utf8)
            try FileManager.default.setAttributes([.posixPermissions: 0o755], ofItemAtPath: dest)
            print(dest)
            return 0
        } catch {
            fputs("\(error)\n", stderr)
            return 1
        }
    }
}
