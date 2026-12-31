import Foundation
import Darwin

public struct LocalizedText: Codable {
    public var ru: String
    public var en: String
    public var be: String?
    public var uk: String?
    public var ka: String?
    public var kk: String?
    public var lt: String?
    public var et: String?
    public var pl: String?
    public var mn: String?
    public var zhHans: String?
    enum CodingKeys: String, CodingKey {
        case ru, en, be, uk, ka, kk, lt, et, pl, mn
        case zhHans = "zh-Hans"
    }
    public func text(_ lang: String) -> String {
        let chosen: String?
        switch lang {
        case "ru": chosen = ru
        case "en": chosen = en
        case "be": chosen = be
        case "uk": chosen = uk
        case "ka": chosen = ka
        case "kk": chosen = kk
        case "lt": chosen = lt
        case "et": chosen = et
        case "pl": chosen = pl
        case "mn": chosen = mn
        case "zh-Hans": chosen = zhHans
        default: chosen = nil
        }
        if let chosen, !chosen.isEmpty { return chosen }
        if !en.isEmpty { return en }
        return ru
    }
}

public struct Tweak: Codable, Identifiable {
    public var id: String
    public var category: String
    public var ui_category: String?
    public var title: LocalizedText
    public var description: LocalizedText
    public var risk: String
    public var reversible: Bool
    public var requires_restart: String
    public var requires_admin: Bool?
    public var check: String
    public var apply: String
    public var undo: String
    public var check_applied: String?
    public var control_type: String?
    public var tags: [String]?
    public var applies_to: [String]?
    public var manual_only: Bool?
    public var conflicts_with: [String]?
}

public struct Preset: Codable {
    public var id: String
    public var title: LocalizedText
    public var summary: LocalizedText
    public var tweaks: [String: [String]]
}

public struct CommandResult: Codable {
    public var tweakId: String
    public var op: String
    public var exitCode: Int32
    public var stdout: String
    public var stderr: String
    public var exceptionType: String?
    public var timestamp: String
}

public enum EngineError: Error {
    case message(String)
}

public final class Engine {
    public static let hostsStart = "# >>> SuperTweaker v3 START"
    public static let hostsEnd = "# <<< SuperTweaker v3 END"

    public let catalogDir: URL
    public let dataDir: URL
    public private(set) var tweaks: [String: Tweak] = [:]

    public init(catalogDir: URL) throws {
        self.catalogDir = catalogDir
        if geteuid() == 0 {
            self.dataDir = URL(fileURLWithPath: "/Library/Application Support/SuperTweaker")
        } else if let override = ProcessInfo.processInfo.environment["SUPERTWEAKER_HOME"], !override.isEmpty {
            self.dataDir = URL(fileURLWithPath: override)
        } else {
            let home = FileManager.default.homeDirectoryForCurrentUser
            self.dataDir = home.appendingPathComponent("Library/Application Support/SuperTweaker")
        }
        try FileManager.default.createDirectory(at: dataDir.appendingPathComponent("logs"), withIntermediateDirectories: true)
        let data = try Data(contentsOf: catalogDir.appendingPathComponent("macos.json"))
        let list = try JSONDecoder().decode([Tweak].self, from: data)
        tweaks = Dictionary(uniqueKeysWithValues: list.map { ($0.id, $0) })
    }

    public func loadPresets() throws -> [String: Preset] {
        let data = try Data(contentsOf: catalogDir.appendingPathComponent("presets.json"))
        return try JSONDecoder().decode([String: Preset].self, from: data)
    }

    public func ensureBaseline(ids: [String]) throws {
        let lockPath = dataDir.appendingPathComponent("baseline.lock").path
        let lockFd = open(lockPath, O_CREAT | O_RDWR, 0o644)
        if lockFd >= 0 { flock(lockFd, LOCK_EX) }
        defer {
            if lockFd >= 0 {
                flock(lockFd, LOCK_UN)
                close(lockFd)
            }
        }
        let path = dataDir.appendingPathComponent("baseline.json")
        var snapshot: [String: Any] = [
            "created": ISO8601DateFormatter().string(from: Date()),
            "protected": true,
            "tweaks": [:] as [String: Any],
        ]
        var saved: [String: Any] = [:]
        let existed = FileManager.default.fileExists(atPath: path.path)
        if existed {
            let data = try Data(contentsOf: path)
            guard let json = try JSONSerialization.jsonObject(with: data) as? [String: Any] else {
                let corrupt = path.path + ".corrupt-" + ISO8601DateFormatter().string(from: Date()).replacingOccurrences(of: ":", with: "")
                try FileManager.default.copyItem(atPath: path.path, toPath: corrupt)
                throw EngineError.message("baseline.json is corrupt; copy saved to \(corrupt)")
            }
            snapshot["created"] = json["created"] ?? snapshot["created"]
            saved = json["tweaks"] as? [String: Any] ?? [:]
        }
        var added = 0
        for id in ids {
            if saved[id] != nil { continue }
            guard let tweak = tweaks[id] else { continue }
            let result = run(tweak.check)
            saved[id] = ["stdout": result.stdout, "exitCode": result.exitCode, "existed": result.exitCode == 0]
            added += 1
        }
        snapshot["tweaks"] = saved
        if added == 0 && existed { return }
        let data = try JSONSerialization.data(withJSONObject: snapshot, options: [.prettyPrinted])
        try data.write(to: path, options: .atomic)
        log(CommandResult(tweakId: "", op: "baseline", exitCode: 0, stdout: path.path, stderr: "", exceptionType: nil, timestamp: ISO8601DateFormatter().string(from: Date())))
        if !existed {
            _ = run("tmutil localsnapshot")
        }
    }

    public func applyMany(ids: [String], op: String) -> CommandResult {
        if op == "apply" {
            do { try ensureBaseline(ids: ids) } catch {
                return CommandResult(tweakId: "", op: op, exitCode: 1, stdout: "", stderr: String(describing: error), exceptionType: String(describing: type(of: error)), timestamp: ISO8601DateFormatter().string(from: Date()))
            }
        }
        var adminCommands: [String] = []
        var last = CommandResult(tweakId: "", op: op, exitCode: 0, stdout: "", stderr: "", exceptionType: nil, timestamp: ISO8601DateFormatter().string(from: Date()))
        for id in ids {
            guard let tweak = tweaks[id] else { continue }
            if tweak.requires_admin == true && geteuid() != 0 {
                do {
                    let command = try resolve(tweak: tweak, op: op)
                    if command != "__hosts_apply__" && command != "__hosts_undo__" {
                        adminCommands.append(command)
                        continue
                    }
                } catch {
                    last = CommandResult(tweakId: id, op: op, exitCode: 1, stdout: "", stderr: String(describing: error), exceptionType: String(describing: type(of: error)), timestamp: ISO8601DateFormatter().string(from: Date()))
                    continue
                }
            }
            last = apply(id: id, op: op)
        }
        if !adminCommands.isEmpty {
            last = runElevated(adminCommands.joined(separator: " && "))
        }
        return last
    }

    public func apply(id: String, op: String, dryRun: Bool = false) -> CommandResult {
        guard let tweak = tweaks[id] else {
            let missing = CommandResult(tweakId: id, op: op, exitCode: 2, stdout: "", stderr: "unknown tweak id", exceptionType: nil, timestamp: ISO8601DateFormatter().string(from: Date()))
            log(missing)
            return missing
        }
        if op == "restore" && tweak.reversible == false {
            let blocked = CommandResult(tweakId: id, op: op, exitCode: 4, stdout: "", stderr: "tweak is not reversible", exceptionType: nil, timestamp: ISO8601DateFormatter().string(from: Date()))
            log(blocked)
            return blocked
        }
        if op == "apply" && !dryRun {
            do { try ensureBaseline(ids: [id]) } catch {
                let fail = CommandResult(tweakId: id, op: op, exitCode: 1, stdout: "", stderr: String(describing: error), exceptionType: String(describing: type(of: error)), timestamp: ISO8601DateFormatter().string(from: Date()))
                log(fail)
                return fail
            }
        }
        do {
            let command = try resolve(tweak: tweak, op: op)
            if dryRun {
                let preview = CommandResult(tweakId: id, op: op, exitCode: 0, stdout: command, stderr: "", exceptionType: nil, timestamp: ISO8601DateFormatter().string(from: Date()))
                log(preview)
                return preview
            }
            var result: CommandResult
            if command == "__hosts_apply__" {
                result = try hostsEdit(add: true)
            } else if command == "__hosts_undo__" {
                result = try hostsEdit(add: false)
            } else if tweak.requires_admin == true && geteuid() != 0 {
                result = runElevated(command)
            } else {
                result = run(command)
            }
            result.tweakId = id
            result.op = op
            if op == "apply" && result.exitCode == 0, let expected = tweak.check_applied, !expected.isEmpty {
                let verify = run(tweak.check)
                if !verify.stdout.contains(expected) {
                    result.exitCode = 3
                    result.stderr += " state did not match expected value"
                }
            }
            log(result)
            return result
        } catch {
            let fail = CommandResult(tweakId: id, op: op, exitCode: 1, stdout: "", stderr: String(describing: error), exceptionType: String(describing: type(of: error)), timestamp: ISO8601DateFormatter().string(from: Date()))
            log(fail)
            return fail
        }
    }

    private func resolve(tweak: Tweak, op: String) throws -> String {
        if op == "status" { return tweak.check }
        var command = op == "restore" ? tweak.undo : tweak.apply
        if op == "restore", command != "supertweaker-baseline-restore", command != "supertweaker-hosts-undo" {
            if let deleted = restoreMissingDefault(tweak) {
                command = deleted
            } else if let saved = restoreSavedDefault(tweak) {
                command = saved
            }
        }
        if command == "supertweaker-hosts-apply" { return "__hosts_apply__" }
        if command == "supertweaker-hosts-undo" { return "__hosts_undo__" }
        if command == "supertweaker-baseline-restore" {
            if tweak.id == "mac_terminal_utf8" {
                return try restoreTerminalEncodings(tweak)
            }
            if let deleted = restoreMissingDefault(tweak) { return deleted }
            if let saved = restoreSavedDefault(tweak) { return saved }
            return try restoreFromBaseline(tweak)
        }
        if command.contains("/etc/launchd.conf") {
            throw EngineError.message("/etc/launchd.conf is not supported")
        }
        return command
    }

    private func restoreMissingDefault(_ tweak: Tweak) -> String? {
        let path = dataDir.appendingPathComponent("baseline.json")
        guard let data = try? Data(contentsOf: path),
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let tweaks = json["tweaks"] as? [String: Any],
              let saved = tweaks[tweak.id] as? [String: Any] else { return nil }
        let existed = saved["existed"] as? Bool ?? ((saved["exitCode"] as? Int) == 0)
        guard existed == false else { return nil }
        let parts = tweak.apply.split(separator: " ").map(String.init)
        guard parts.count >= 4, parts[0] == "defaults", parts[1] == "write" else { return nil }
        var command = "defaults delete \(parts[2]) \(parts[3])"
        if tweak.undo.contains("killall") {
            let kill = tweak.undo.split(separator: "&").map { $0.trimmingCharacters(in: .whitespaces) }.first { $0.hasPrefix("killall") }
            if let kill { command += " && \(kill)" }
        }
        return command
    }

    private func restoreSavedDefault(_ tweak: Tweak) -> String? {
        let path = dataDir.appendingPathComponent("baseline.json")
        guard let data = try? Data(contentsOf: path),
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let tweaks = json["tweaks"] as? [String: Any],
              let saved = tweaks[tweak.id] as? [String: Any] else { return nil }
        let existed = saved["existed"] as? Bool ?? ((saved["exitCode"] as? Int) == 0)
        guard existed else { return nil }
        let parts = tweak.apply.split(separator: " ").map(String.init)
        guard parts.count >= 4, parts[0] == "defaults", parts[1] == "write" else { return nil }
        let stdout = (saved["stdout"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        guard let value = stdout.split(separator: "\n").last.map(String.init)?.trimmingCharacters(in: .whitespacesAndNewlines), !value.isEmpty else { return nil }
        let flag = parts.count >= 5 && parts[4].hasPrefix("-") ? parts[4] : ""
        let quoted = value.replacingOccurrences(of: "'", with: "'\\''")
        var command = flag.isEmpty
            ? "defaults write \(parts[2]) \(parts[3]) '\(quoted)'"
            : "defaults write \(parts[2]) \(parts[3]) \(flag) '\(quoted)'"
        if tweak.undo.contains("killall") {
            let kill = tweak.undo.split(separator: "&").map { $0.trimmingCharacters(in: .whitespaces) }.first { $0.hasPrefix("killall") }
            if let kill { command += " && \(kill) || true" }
        }
        return command
    }

    private func restoreTerminalEncodings(_ tweak: Tweak) throws -> String {
        let path = dataDir.appendingPathComponent("baseline.json")
        guard let data = try? Data(contentsOf: path),
              let json = try JSONSerialization.jsonObject(with: data) as? [String: Any],
              let tweaks = json["tweaks"] as? [String: Any],
              let saved = tweaks[tweak.id] as? [String: Any] else {
            throw EngineError.message("baseline missing")
        }
        let existed = saved["existed"] as? Bool ?? false
        if !existed {
            return "defaults delete com.apple.Terminal StringEncodings"
        }
        let stdout = saved["stdout"] as? String ?? ""
        let numbers = stdout.split(whereSeparator: { !$0.isNumber }).map(String.init).filter { !$0.isEmpty }
        guard !numbers.isEmpty else {
            throw EngineError.message("baseline terminal encodings missing")
        }
        return "defaults write com.apple.Terminal StringEncodings -array " + numbers.joined(separator: " ")
    }

    private func restoreFromBaseline(_ tweak: Tweak) throws -> String {
        let path = dataDir.appendingPathComponent("baseline.json")
        guard let data = try? Data(contentsOf: path),
              let json = try JSONSerialization.jsonObject(with: data) as? [String: Any],
              let tweaks = json["tweaks"] as? [String: Any],
              let saved = tweaks[tweak.id] as? [String: Any] else {
            throw EngineError.message("baseline missing")
        }
        if !tweak.undo.isEmpty && tweak.undo != "supertweaker-baseline-restore" {
            return tweak.undo
        }
        let stdout = (saved["stdout"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        if stdout.isEmpty {
            throw EngineError.message("baseline entry missing")
        }
        if tweak.id == "mac_terminal_unlimited_scrollback" {
            let value = stdout.split(separator: "\n").last.map(String.init)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
            guard let number = Int(value) else {
                throw EngineError.message("baseline scrollback missing")
            }
            return "/usr/libexec/PlistBuddy -c \"Set :'Window Settings':Basic:ScrollbackLines \(number)\" ~/Library/Preferences/com.apple.Terminal.plist"
        }
        if tweak.id == "mac_sysctl_maxsockbuf_8m" {
            let value = stdout.split(separator: "\n").last.map(String.init)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
            guard Int(value) != nil else {
                throw EngineError.message("baseline maxsockbuf missing")
            }
            return "launchctl bootout system /Library/LaunchDaemons/io.teamofcats.supertweaker.maxsockbuf.plist; rm -f /Library/LaunchDaemons/io.teamofcats.supertweaker.maxsockbuf.plist; sysctl -w kern.ipc.maxsockbuf=\(value)"
        }
        if tweak.id == "mac_mouse_linear_scaling_v31" {
            let value = stdout.split(separator: "\n").last.map(String.init)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
            guard Double(value) != nil else {
                throw EngineError.message("baseline mouse scaling missing")
            }
            return "defaults write NSGlobalDomain com.apple.mouse.scaling -float \(value)"
        }
        throw EngineError.message("baseline restore is not implemented for this tweak")
    }

    public func run(_ command: String, timeout: TimeInterval = 60) -> CommandResult {
        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: "/bin/bash")
        proc.arguments = ["-c", command]
        let out = Pipe()
        let err = Pipe()
        proc.standardOutput = out
        proc.standardError = err
        do {
            try proc.run()
            let group = DispatchGroup()
            var stdoutData = Data()
            var stderrData = Data()
            group.enter()
            DispatchQueue.global().async {
                stdoutData = out.fileHandleForReading.readDataToEndOfFile()
                group.leave()
            }
            group.enter()
            DispatchQueue.global().async {
                stderrData = err.fileHandleForReading.readDataToEndOfFile()
                group.leave()
            }
            let deadline = Date().addingTimeInterval(timeout)
            while proc.isRunning && Date() < deadline {
                Thread.sleep(forTimeInterval: 0.05)
            }
            if proc.isRunning {
                proc.terminate()
                Thread.sleep(forTimeInterval: 0.2)
                if proc.isRunning { kill(proc.processIdentifier, SIGKILL) }
                _ = group.wait(timeout: .now() + 2)
                return CommandResult(tweakId: "", op: "shell", exitCode: 124, stdout: String(data: stdoutData, encoding: .utf8) ?? "", stderr: "timeout", exceptionType: nil, timestamp: ISO8601DateFormatter().string(from: Date()))
            }
            group.wait()
            let stdout = String(data: stdoutData, encoding: .utf8) ?? ""
            let stderr = String(data: stderrData, encoding: .utf8) ?? ""
            return CommandResult(tweakId: "", op: "shell", exitCode: proc.terminationStatus, stdout: stdout, stderr: stderr, exceptionType: nil, timestamp: ISO8601DateFormatter().string(from: Date()))
        } catch {
            return CommandResult(tweakId: "", op: "shell", exitCode: 1, stdout: "", stderr: error.localizedDescription, exceptionType: String(describing: type(of: error)), timestamp: ISO8601DateFormatter().string(from: Date()))
        }
    }

    public func runElevated(_ command: String) -> CommandResult {
        let scriptURL = FileManager.default.temporaryDirectory.appendingPathComponent("supertweaker-\(UUID().uuidString).sh")
        do {
            try command.write(to: scriptURL, atomically: true, encoding: .utf8)
            try FileManager.default.setAttributes([.posixPermissions: 0o700], ofItemAtPath: scriptURL.path)
        } catch {
            return CommandResult(tweakId: "", op: "elevate", exitCode: 1, stdout: "", stderr: error.localizedDescription, exceptionType: String(describing: type(of: error)), timestamp: ISO8601DateFormatter().string(from: Date()))
        }
        defer { try? FileManager.default.removeItem(at: scriptURL) }
        let quoted = scriptURL.path.replacingOccurrences(of: "\\", with: "\\\\").replacingOccurrences(of: "\"", with: "\\\"")
        let script = "do shell script \"/bin/bash \" & quoted form of \"\(quoted)\" with administrator privileges"
        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: "/usr/bin/osascript")
        proc.arguments = ["-"]
        let stdin = Pipe()
        let out = Pipe()
        let err = Pipe()
        proc.standardInput = stdin
        proc.standardOutput = out
        proc.standardError = err
        do {
            try proc.run()
            stdin.fileHandleForWriting.write(Data(script.utf8))
            try stdin.fileHandleForWriting.close()
            let group = DispatchGroup()
            var stdoutData = Data()
            var stderrData = Data()
            group.enter()
            DispatchQueue.global().async {
                stdoutData = out.fileHandleForReading.readDataToEndOfFile()
                group.leave()
            }
            group.enter()
            DispatchQueue.global().async {
                stderrData = err.fileHandleForReading.readDataToEndOfFile()
                group.leave()
            }
            proc.waitUntilExit()
            group.wait()
            return CommandResult(
                tweakId: "",
                op: "elevate",
                exitCode: proc.terminationStatus,
                stdout: String(data: stdoutData, encoding: .utf8) ?? "",
                stderr: String(data: stderrData, encoding: .utf8) ?? "",
                exceptionType: nil,
                timestamp: ISO8601DateFormatter().string(from: Date())
            )
        } catch {
            return CommandResult(tweakId: "", op: "elevate", exitCode: 1, stdout: "", stderr: error.localizedDescription, exceptionType: String(describing: type(of: error)), timestamp: ISO8601DateFormatter().string(from: Date()))
        }
    }

    private func hostsEdit(add: Bool) throws -> CommandResult {
        let path: String
        if geteuid() == 0 {
            path = "/etc/hosts"
        } else {
            path = ProcessInfo.processInfo.environment["SUPERTWEAKER_HOSTS"] ?? "/etc/hosts"
        }
        let url = URL(fileURLWithPath: path)
        let original = (try? String(contentsOf: url, encoding: .utf8)) ?? ""
        var lines = original.split(separator: "\n", omittingEmptySubsequences: false).map(String.init)
        if lines.last == "" { lines.removeLast() }
        let starts = lines.enumerated().filter { $0.element.trimmingCharacters(in: .whitespaces) == Self.hostsStart }.map(\.offset)
        let ends = lines.enumerated().filter { $0.element.trimmingCharacters(in: .whitespaces) == Self.hostsEnd }.map(\.offset)
        if starts.count > 1 || ends.count > 1 || (starts.count == 1) != (ends.count == 1) || (starts.count == 1 && starts[0] >= ends[0]) {
            throw EngineError.message("hosts markers are damaged or duplicated")
        }
        if starts.count == 1 {
            lines.removeSubrange(starts[0]...ends[0])
        }
        if add {
            lines.append(contentsOf: [
                Self.hostsStart,
                "0.0.0.0 vortex.data.microsoft.com",
                "0.0.0.0 settings-win.data.microsoft.com",
                Self.hostsEnd,
            ])
        }
        let body = lines.joined(separator: "\n") + "\n"
        let tmp = FileManager.default.temporaryDirectory.appendingPathComponent("supertweaker-hosts-\(UUID().uuidString)")
        try body.write(to: tmp, atomically: true, encoding: .utf8)
        try FileManager.default.setAttributes([.posixPermissions: 0o644], ofItemAtPath: tmp.path)
        let stamp = ISO8601DateFormatter().string(from: Date()).replacingOccurrences(of: ":", with: "")
        let command = "cp \(shellQuote(path)) \(shellQuote(path)).supertweaker-\(stamp).bak; /usr/bin/install -m 0644 \(shellQuote(tmp.path)) \(shellQuote(path)); rm -f \(shellQuote(tmp.path)); /usr/bin/dscacheutil -flushcache; /usr/bin/killall -HUP mDNSResponder"
        let result = geteuid() == 0 ? run(command) : runElevated(command)
        if result.exitCode != 0 {
            try? FileManager.default.removeItem(at: tmp)
        }
        return CommandResult(tweakId: "", op: add ? "hosts-apply" : "hosts-undo", exitCode: result.exitCode, stdout: result.stdout, stderr: result.stderr, exceptionType: result.exceptionType, timestamp: result.timestamp)
    }

    private func log(_ result: CommandResult) {
        let path = dataDir.appendingPathComponent("logs/execution.jsonl")
        do {
            let data = try JSONEncoder().encode(result)
            if let line = String(data: data, encoding: .utf8) {
                if FileManager.default.fileExists(atPath: path.path) {
                    let handle = try FileHandle(forWritingTo: path)
                    try handle.seekToEnd()
                    try handle.write(contentsOf: Data((line + "\n").utf8))
                    try handle.close()
                } else {
                    try (line + "\n").write(to: path, atomically: true, encoding: .utf8)
                }
            }
        } catch {
            fputs("log failure: \(error)\n", stderr)
        }
    }

    private func shellQuote(_ value: String) -> String {
        "'" + value.replacingOccurrences(of: "'", with: "'\\''") + "'"
    }
}
