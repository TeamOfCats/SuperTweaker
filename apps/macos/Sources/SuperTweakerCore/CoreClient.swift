import Foundation

private final class ConcurrentBox: @unchecked Sendable {
    var value: String = ""
}

public enum CoreClient {
    public static func binaryURL() -> URL? {
        let fm = FileManager.default
        var candidates: [URL] = []
        if let override = ProcessInfo.processInfo.environment["SUPERTWEAKER_CORE"], !override.isEmpty {
            candidates.append(URL(fileURLWithPath: override))
        }
        // macOS volumes are usually case-insensitive, so "supertweaker" is the
        // GUI executable "SuperTweaker". The packaged core uses another name.
        if let exe = Bundle.main.executableURL?.deletingLastPathComponent() {
            candidates.append(exe.appendingPathComponent("supertweaker-core"))
        }
        let argv0 = URL(fileURLWithPath: CommandLine.arguments[0]).resolvingSymlinksInPath().deletingLastPathComponent()
        candidates.append(argv0.appendingPathComponent("supertweaker-core"))
        let roots = [argv0, URL(fileURLWithPath: fm.currentDirectoryPath)]
        for start in roots {
            var dir = start
            for _ in 0..<8 {
                candidates.append(dir.appendingPathComponent("core/target/release/supertweaker"))
                candidates.append(dir.appendingPathComponent("core/target/debug/supertweaker"))
                let parent = dir.deletingLastPathComponent()
                if parent.path == dir.path { break }
                dir = parent
            }
        }
        return candidates.first { fm.isExecutableFile(atPath: $0.standardizedFileURL.path) }
    }

    public static func run(args: [String]) -> (Int32, String, String) {
        guard let bin = binaryURL() else {
            return (1, "", "supertweaker core binary not found")
        }
        let proc = Process()
        proc.executableURL = bin
        proc.arguments = args
        var env = ProcessInfo.processInfo.environment
        env["SUPERTWEAKER_ALLOW_MANUAL"] = "1"
        proc.environment = env
        let out = Pipe()
        let err = Pipe()
        proc.standardOutput = out
        proc.standardError = err
        do {
            try proc.run()
        } catch {
            return (1, "", error.localizedDescription)
        }
        let stdoutBox = ConcurrentBox()
        let stderrBox = ConcurrentBox()
        let group = DispatchGroup()
        group.enter()
        DispatchQueue.global(qos: .userInitiated).async {
            stdoutBox.value = String(data: out.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
            group.leave()
        }
        group.enter()
        DispatchQueue.global(qos: .userInitiated).async {
            stderrBox.value = String(data: err.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
            group.leave()
        }
        proc.waitUntilExit()
        group.wait()
        return (proc.terminationStatus, stdoutBox.value, stderrBox.value)
    }

    public static func catalogHash() -> String {
        let (_, stdout, _) = run(args: ["--os", "macos", "catalog-hash"])
        return stdout.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    public static func apply(id: String, op: String, dryRun: Bool = false) -> CommandResult {
        var args = ["--json", "--os", "macos", op]
        if dryRun { args.append("--dry-run") }
        args.append(id)
        let (code, stdout, stderr) = run(args: args)
        if let data = stdout.data(using: .utf8),
           let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
           let results = obj["results"] as? [[String: Any]],
           let first = results.first {
            return CommandResult(
                tweakId: first["tweakId"] as? String ?? id,
                op: first["op"] as? String ?? op,
                exitCode: Int32(first["exitCode"] as? Int ?? Int(code)),
                stdout: first["stdout"] as? String ?? "",
                stderr: first["stderr"] as? String ?? stderr,
                exceptionType: first["exceptionType"] as? String,
                timestamp: ""
            )
        }
        return CommandResult(tweakId: id, op: op, exitCode: code == 0 ? 1 : code, stdout: stdout, stderr: stderr, exceptionType: nil, timestamp: "")
    }

    public static func statusMany(ids: [String]) -> [String: String] {
        guard !ids.isEmpty else { return [:] }
        let ( _, stdout, _) = run(args: ["--json", "--os", "macos", "status"] + ids)
        var map: [String: String] = [:]
        if let data = stdout.data(using: .utf8),
           let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
           let results = obj["results"] as? [[String: Any]] {
            for row in results {
                if let id = row["tweakId"] as? String {
                    map[id] = (row["status"] as? String) ?? "idle"
                }
            }
        }
        return map
    }

    public static func elevate(ids: [String], op: String) -> CommandResult {
        guard let bin = binaryURL() else {
            return CommandResult(tweakId: ids.first ?? "", op: op, exitCode: 1, stdout: "", stderr: "core binary missing", exceptionType: nil, timestamp: "")
        }
        guard ["apply", "restore", "status"].contains(op) else {
            return CommandResult(tweakId: ids.first ?? "", op: op, exitCode: 2, stdout: "", stderr: "invalid helper op", exceptionType: nil, timestamp: "")
        }
        let joined = ids.joined(separator: ",")
        let hash = catalogHash()
        let command = "\(shellQuote(bin.path)) --helper \(shellQuote(op)) \(shellQuote(joined)) --catalog-hash \(shellQuote(hash))"
        let script = "do shell script \(appleQuote(command)) with administrator privileges"
        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: "/usr/bin/osascript")
        proc.arguments = ["-e", script]
        let out = Pipe()
        let err = Pipe()
        proc.standardOutput = out
        proc.standardError = err
        do { try proc.run() } catch {
            return CommandResult(tweakId: ids.first ?? "", op: op, exitCode: 1, stdout: "", stderr: error.localizedDescription, exceptionType: nil, timestamp: "")
        }
        let stdoutBox = ConcurrentBox()
        let stderrBox = ConcurrentBox()
        let group = DispatchGroup()
        group.enter()
        DispatchQueue.global(qos: .userInitiated).async {
            stdoutBox.value = String(data: out.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
            group.leave()
        }
        group.enter()
        DispatchQueue.global(qos: .userInitiated).async {
            stderrBox.value = String(data: err.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
            group.leave()
        }
        proc.waitUntilExit()
        group.wait()
        return CommandResult(tweakId: ids.joined(separator: ","), op: op, exitCode: proc.terminationStatus, stdout: stdoutBox.value, stderr: stderrBox.value, exceptionType: nil, timestamp: "")
    }

    private static func shellQuote(_ value: String) -> String {
        "'" + value.replacingOccurrences(of: "'", with: "'\\''") + "'"
    }

    private static func appleQuote(_ value: String) -> String {
        let escaped = value
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"")
            .replacingOccurrences(of: "\n", with: "\\n")
            .replacingOccurrences(of: "\r", with: "\\r")
            .replacingOccurrences(of: "\t", with: "\\t")
        return "\"" + escaped + "\""
    }
}
