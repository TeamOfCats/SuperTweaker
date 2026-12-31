import XCTest
@testable import SuperTweakerCore

final class EngineTests: XCTestCase {
    private var catalog: URL {
        URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent()
            .deletingLastPathComponent()
            .deletingLastPathComponent()
            .deletingLastPathComponent()
            .deletingLastPathComponent()
            .appendingPathComponent("catalog")
    }

    func testDryRunDoesNotWriteBaseline() throws {
        let home = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        setenv("SUPERTWEAKER_HOME", home.path, 1)
        defer { unsetenv("SUPERTWEAKER_HOME") }
        let engine = try Engine(catalogDir: catalog)
        let result = engine.apply(id: "mac_dock_show_process_indicators", op: "apply", dryRun: true)
        XCTAssertEqual(result.exitCode, 0)
        XCTAssertFalse(FileManager.default.fileExists(atPath: engine.dataDir.appendingPathComponent("baseline.json").path))
    }

    func testCorruptBaselineIsNotOverwritten() throws {
        let home = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        setenv("SUPERTWEAKER_HOME", home.path, 1)
        defer { unsetenv("SUPERTWEAKER_HOME") }
        let engine = try Engine(catalogDir: catalog)
        let baseline = engine.dataDir.appendingPathComponent("baseline.json")
        try "{".write(to: baseline, atomically: true, encoding: .utf8)
        XCTAssertThrowsError(try engine.ensureBaseline(ids: ["mac_dock_show_process_indicators"]))
        XCTAssertEqual(try String(contentsOf: baseline, encoding: .utf8), "{")
    }

    func testRunReadsLargeStdoutAndStderr() throws {
        let engine = try Engine(catalogDir: catalog)
        let result = engine.run("python3 -c \"import sys; sys.stdout.write('o'*120000); sys.stderr.write('e'*120000)\"")
        XCTAssertEqual(result.exitCode, 0)
        XCTAssertEqual(result.stdout.count, 120000)
        XCTAssertEqual(result.stderr.count, 120000)
    }

    func testExportOmitsBaselineTokenAndPresetRejectsUnknownVerb() throws {
        let home = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        setenv("SUPERTWEAKER_HOME", home.path, 1)
        defer { unsetenv("SUPERTWEAKER_HOME") }
        let out = home.appendingPathComponent("out.sh")
        try FileManager.default.createDirectory(at: home, withIntermediateDirectories: true)
        let exportCode = CLI.run(args: ["SuperTweaker", "export", "--out", out.path, "mac_terminal_utf8"], catalog: catalog)
        XCTAssertEqual(exportCode, 0)
        let script = try String(contentsOf: out, encoding: .utf8)
        XCTAssertFalse(script.contains("supertweaker-baseline-restore"))
        let bad = CLI.run(args: ["SuperTweaker", "preset", "foo", "gaming"], catalog: catalog)
        XCTAssertEqual(bad, 2)
        let dry = CLI.run(args: ["SuperTweaker", "preset", "apply", "--dry-run", "gaming"], catalog: catalog)
        XCTAssertEqual(dry, 0)
    }

    func testBaselineRevertUsesSavedDefault() throws {
        let home = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        setenv("SUPERTWEAKER_HOME", home.path, 1)
        defer { unsetenv("SUPERTWEAKER_HOME") }
        let engine = try Engine(catalogDir: catalog)
        let baseline = engine.dataDir.appendingPathComponent("baseline.json")
        let payload = """
        {"created":"now","protected":true,"tweaks":{"mac_dock_show_process_indicators":{"stdout":"0\\n","exitCode":0,"existed":true}}}
        """
        try payload.write(to: baseline, atomically: true, encoding: .utf8)
        let result = engine.apply(id: "mac_dock_show_process_indicators", op: "restore", dryRun: true)
        XCTAssertEqual(result.exitCode, 0)
        XCTAssertFalse(result.stdout.contains("supertweaker-baseline-restore"))
        XCTAssertTrue(result.stdout.contains("defaults write com.apple.dock show-process-indicators"))
    }

    func testCoreClientParsesRealStatusJson() throws {
        let root = catalog.deletingLastPathComponent()
        let candidates = [
            root.appendingPathComponent("core/target/release/supertweaker"),
            root.appendingPathComponent("core/target/debug/supertweaker"),
        ]
        guard candidates.contains(where: { FileManager.default.isExecutableFile(atPath: $0.path) }) else {
            throw XCTSkip("build the shared core before the client JSON test")
        }
        setenv("SUPERTWEAKER_CATALOG", catalog.path, 1)
        setenv("SUPERTWEAKER_BACKEND", "fake", 1)
        let binary = candidates.first { FileManager.default.isExecutableFile(atPath: $0.path) }!
        setenv("SUPERTWEAKER_CORE", binary.path, 1)
        defer { unsetenv("SUPERTWEAKER_CORE") }
        let (code, stdout, stderr) = CoreClient.run(args: ["--json", "--os", "macos", "status", "mac_finder_show_all_extensions", "mac_dock_show_process_indicators"])
        let map = CoreClient.statusMany(ids: ["mac_finder_show_all_extensions", "mac_dock_show_process_indicators"])
        XCTAssertNotNil(map["mac_finder_show_all_extensions"], "CoreClient did not parse core JSON (exit \(code)): \(stdout) \(stderr)")
    }
}
