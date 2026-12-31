import SwiftUI
import AppKit
import Darwin

enum CatalogLocator {
    static func find() -> URL {
        let cwd = URL(fileURLWithPath: FileManager.default.currentDirectoryPath)
        let exe = URL(fileURLWithPath: CommandLine.arguments[0]).deletingLastPathComponent()
        let candidates = [
            cwd.appendingPathComponent("catalog"),
            cwd.appendingPathComponent("../../catalog"),
            exe.appendingPathComponent("catalog"),
            exe.appendingPathComponent("../../catalog"),
            Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/catalog"),
            Bundle.main.resourceURL?.appendingPathComponent("catalog"),
        ].compactMap { $0 }
        for url in candidates where FileManager.default.fileExists(atPath: url.appendingPathComponent("macos.json").path) {
            return url
        }
        return Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/catalog")
    }
}

@main
struct SuperTweakerApp: App {
    init() {
        if geteuid() == 0 {
            fputs("SuperTweaker must not run as root.\n", stderr)
            exit(1)
        }
        if CLI.wantsCLI(CommandLine.arguments) {
            exit(CLI.run(args: CommandLine.arguments, catalog: CatalogLocator.find()))
        }
    }

    var body: some Scene {
        WindowGroup {
            ContentView()
                .frame(minWidth: 920, minHeight: 620)
        }
        .defaultSize(width: 1180, height: 760)
        .commands {
            CommandGroup(replacing: .appInfo) {
                Button("About SuperTweaker") {
                    NotificationCenter.default.post(name: .showAbout, object: nil)
                }
            }
        }
    }
}

extension Notification.Name {
    static let showAbout = Notification.Name("showAbout")
}

enum AppTheme: String, CaseIterable, Identifiable {
    case native, workshop, terminal, contrast
    var id: String { rawValue }
    func title(_ lang: String) -> String {
        switch (self, lang) {
        case (.native, "ru"): return "Как в системе"
        case (.native, _): return "Match the system"
        case (.workshop, "ru"): return "Мастерская"
        case (.workshop, _): return "Workshop"
        case (.terminal, "ru"): return "Терминал"
        case (.terminal, _): return "Terminal"
        case (.contrast, "ru"): return "Контраст"
        case (.contrast, _): return "High contrast"
        }
    }
}

struct ContentView: View {
    @State private var engine: Engine?
    @State private var presets: [String: Preset] = [:]
    @State private var selection: String? = "quick"
    @State private var query = ""
    @State private var lang = UserDefaults.standard.string(forKey: "st.lang") ?? "ru"
    @State private var theme = AppTheme(rawValue: UserDefaults.standard.string(forKey: "st.theme") ?? "native") ?? .native
    @State private var errorText = ""
    @State private var loadError = ""
    @State private var applied: Set<String> = []
    @State private var selectedTweak: Tweak?

    var body: some View {
        NavigationSplitView {
            sidebar
        } detail: {
            HSplitView {
                VStack(spacing: 0) {
                    detail
                    Divider()
                    HStack {
                        Text(lang == "ru"
                             ? "CLI: SuperTweaker list | apply | revert | preset | export"
                             : "CLI: SuperTweaker list | apply | revert | preset | export")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                        Spacer()
                    }
                    .padding(8)
                }
                inspector
                    .frame(minWidth: 240, idealWidth: 280)
            }
        }
        .searchable(text: $query, prompt: lang == "ru" ? "Поиск по каталогу" : "Search the catalog")
        .preferredColorScheme(theme == .terminal || theme == .contrast ? .dark : nil)
        .tint(accent)
        .onAppear(perform: load)
        .onReceive(NotificationCenter.default.publisher(for: .showAbout)) { _ in
            selection = "about"
        }
        .onChange(of: lang) { _, value in UserDefaults.standard.set(value, forKey: "st.lang") }
        .onChange(of: theme) { _, value in UserDefaults.standard.set(value.rawValue, forKey: "st.theme") }
        .onChange(of: selection) { _, _ in refreshVisibleStatus() }
    }

    private var accent: Color {
        switch theme {
        case .native: return .accentColor
        case .workshop: return Color(red: 0.60, green: 0.36, blue: 0.18)
        case .terminal: return Color(red: 0.77, green: 0.57, blue: 0.16)
        case .contrast: return .yellow
        }
    }

    private var sidebar: some View {
        List(selection: $selection) {
            Section(lang == "ru" ? "Настройка" : "Setup") {
                Label(lang == "ru" ? "Быстрая настройка" : "Quick Setup", systemImage: "slider.horizontal.3").tag("quick")
                Label(lang == "ru" ? "Подборки" : "Collections", systemImage: "square.stack.3d.up").tag("presets")
            }
            Section(lang == "ru" ? "Каталог" : "Catalog") {
                ForEach(categories, id: \.self) { key in
                    Label(categoryTitle(key), systemImage: categoryIcon(key)).tag(key)
                }
            }
            Section(lang == "ru" ? "Приложение" : "App") {
                Label(lang == "ru" ? "Инструменты" : "Tools", systemImage: "wrench.and.screwdriver").tag("tools-page")
                Label(lang == "ru" ? "Резервные копии и откат" : "Backups & Restore", systemImage: "externaldrive").tag("backups")
                Label(lang == "ru" ? "Настройки" : "Settings", systemImage: "gearshape").tag("settings")
                Label(lang == "ru" ? "О программе" : "About", systemImage: "info.circle").tag("about")
            }
        }
        .listStyle(.sidebar)
        .navigationSplitViewColumnWidth(min: 220, ideal: 250)
        .navigationTitle("SuperTweaker")
    }

    private var categories: [String] {
        guard let engine else { return [] }
        let present = Set(engine.tweaks.values.compactMap { $0.ui_category })
        return ["system", "privacy", "ui-explorer", "network", "gaming", "services", "power", "cleanup", "security-update", "tools"].filter { present.contains($0) }
    }

    private func categoryTitle(_ key: String) -> String {
        let ru = lang == "ru"
        switch key {
        case "system": return ru ? "Система и производительность" : "System & Performance"
        case "privacy": return ru ? "Конфиденциальность" : "Privacy"
        case "ui-explorer": return ru ? "Интерфейс" : "UI & Finder"
        case "network": return ru ? "Сеть" : "Network"
        case "gaming": return ru ? "Игры, звук и GPU" : "Gaming, Audio & GPU"
        case "services": return ru ? "Службы" : "Services"
        case "power": return ru ? "Питание" : "Power"
        case "cleanup": return ru ? "Очистка" : "Cleanup"
        case "security-update": return ru ? "Безопасность" : "Security"
        case "tools": return ru ? "Каталог инструментов" : "Tools catalog"
        default: return key
        }
    }

    private func categoryIcon(_ key: String) -> String {
        switch key {
        case "system": return "cpu"
        case "privacy": return "hand.raised"
        case "ui-explorer": return "macwindow"
        case "network": return "network"
        case "gaming": return "gamecontroller"
        case "services": return "switch.2"
        case "power": return "bolt"
        case "cleanup": return "trash"
        case "security-update": return "lock.shield"
        default: return "hammer"
        }
    }

    @ViewBuilder
    private var detail: some View {
        if !loadError.isEmpty {
            Text(loadError).padding()
        } else if selection == "about" {
            about
        } else if selection == "presets" {
            presetsView
        } else if selection == "settings" {
            settings
        } else if selection == "backups" {
            backups
        } else if selection == "tools-page" {
            tools
        } else {
            tweakList
        }
    }

    private var tweakList: some View {
        let items = filteredTweaks()
        return List(items) { tweak in
            HStack(alignment: .top, spacing: 12) {
                VStack(alignment: .leading, spacing: 3) {
                    Text(tweak.title.text(lang)).font(theme == .terminal ? .system(.body, design: .monospaced) : .body)
                    Text(tweak.description.text(lang)).font(.caption).foregroundStyle(.secondary).lineLimit(2)
                    HStack(spacing: 8) {
                        if tweak.risk != "safe" {
                            Text(tweak.risk).font(.caption2).foregroundStyle(.secondary)
                        }
                        if let versions = tweak.applies_to, !versions.isEmpty {
                            Text(versions.joined(separator: " · ")).font(.caption2).foregroundStyle(.tertiary)
                        } else {
                            Text(tweak.id).font(.caption2).foregroundStyle(.tertiary)
                        }
                    }
                }
                Spacer()
                if tweak.control_type == "info" {
                    Text(lang == "ru" ? "Справка" : "Info").foregroundStyle(.secondary)
                } else if tweak.control_type == "action" || !tweak.reversible {
                    Button(lang == "ru" ? "Выполнить" : "Run") { apply(tweak, op: "apply") }
                } else {
                    Toggle("", isOn: Binding(
                        get: { applied.contains(tweak.id) },
                        set: { on in
                            apply(tweak, op: on ? "apply" : "restore")
                        }
                    ))
                    .toggleStyle(.switch)
                    .labelsHidden()
                }
            }
            .padding(.vertical, 4)
            .contentShape(Rectangle())
            .onTapGesture { selectedTweak = tweak }
        }
        .overlay(alignment: .bottom) {
            if !errorText.isEmpty {
                Text(errorText).font(.caption).padding(8)
            }
        }
    }

    private var inspector: some View {
        VStack(alignment: .leading, spacing: 10) {
            if let tweak = selectedTweak {
                Text(tweak.title.text(lang)).font(.headline)
                Text(tweak.id).font(.caption).foregroundStyle(.secondary)
                Text(tweak.description.text(lang)).font(.callout)
                Text("\(tweak.risk) · \(tweak.requires_restart)").font(.caption).foregroundStyle(.secondary)
                if let versions = tweak.applies_to, !versions.isEmpty {
                    Text(versions.joined(separator: ", ")).font(.caption).foregroundStyle(.secondary)
                }
                ScrollView {
                    Text(tweak.apply).font(.system(.caption, design: .monospaced)).textSelection(.enabled)
                }
            } else {
                Text(lang == "ru" ? "Выберите твик, чтобы увидеть команду и версии ОС." : "Select a tweak to see the command and OS versions.")
                    .foregroundStyle(.secondary)
            }
            Spacer()
        }
        .padding(16)
        .background(theme == .workshop ? Color(red: 0.95, green: 0.93, blue: 0.90) : Color.clear)
    }

    private var presetsView: some View {
        List(["video", "gaming", "streaming", "audio", "dev", "privacy", "battery", "clean"], id: \.self) { id in
            if let preset = presets[id] {
                let ids = preset.tweaks["macos"] ?? []
                VStack(alignment: .leading, spacing: 6) {
                    Text(preset.title.text(lang)).font(.headline)
                    Text("\(preset.summary.text(lang)) · \(ids.count)").foregroundStyle(.secondary)
                    HStack {
                        Button(lang == "ru" ? "Показать команды" : "Show commands") {
                            errorText = ids.compactMap { engine?.tweaks[$0]?.apply }.joined(separator: "\n")
                        }
                        Button(lang == "ru" ? "Экспорт скрипта" : "Export script") {
                            exportPreset(id: id, ids: ids)
                        }
                        Button(lang == "ru" ? "Применить" : "Apply") {
                            engine?.ensureBaseline(ids: ids)
                            for tweakId in ids {
                                if let tweak = engine?.tweaks[tweakId] {
                                    apply(tweak, op: "apply")
                                }
                            }
                        }
                    }
                }
                .padding(.vertical, 6)
            }
        }
    }

    private var settings: some View {
        Form {
            Picker(lang == "ru" ? "Язык" : "Language", selection: $lang) {
                Text("RU").tag("ru")
                Text("EN").tag("en")
            }
            Picker(lang == "ru" ? "Оформление" : "Appearance", selection: $theme) {
                ForEach(AppTheme.allCases) { item in
                    Text(item.title(lang)).tag(item)
                }
            }
            Text(lang == "ru"
                 ? "По умолчанию остаётся нативный вид macOS. Остальные темы необязательны."
                 : "The default look stays native macOS. Other themes are optional.")
                .foregroundStyle(.secondary)
        }
        .padding()
    }

    private var backups: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(lang == "ru" ? "Резервные копии" : "Backups").font(.title2)
            Text("~/Library/Application Support/SuperTweaker")
                .font(.system(.body, design: .monospaced))
            Button(lang == "ru" ? "Открыть папку данных" : "Open data folder") {
                let url = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/SuperTweaker")
                NSWorkspace.shared.open(url)
            }
            Spacer()
        }
        .padding(24)
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private var tools: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(ProcessInfo.processInfo.operatingSystemVersionString)
            Text(lang == "ru" ? "CLI доступен из того же бинарника: SuperTweaker list" : "The same binary exposes the CLI: SuperTweaker list")
                .foregroundStyle(.secondary)
            Spacer()
        }
        .padding(24)
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private var about: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("SuperTweaker").font(.title2)
            Text("Version 3.1.0").foregroundStyle(.secondary)
            Text(lang == "ru"
                 ? "Спасибо Марку Аддерли (Mark Adderly), автору MakuTweaker. SuperTweaker вдохновлён MakuTweaker. Марк лично разрешил использовать идеи и наработки MakuTweaker."
                 : "Thanks to Mark Adderly, the author of MakuTweaker. SuperTweaker is inspired by MakuTweaker. Mark personally gave permission to use MakuTweaker's ideas and work.")
            Link("MakuTweaker", destination: URL(string: "https://github.com/MarkAdderly/MakuTweaker")!)
            Spacer()
        }
        .padding(24)
        .frame(maxWidth: 640, alignment: .leading)
    }

    private func filteredTweaks() -> [Tweak] {
        guard let engine else { return [] }
        var items = Array(engine.tweaks.values)
        if !query.isEmpty {
            let q = query.lowercased()
            items = items.filter {
                ($0.id + $0.title.text(lang) + $0.description.text(lang) + $0.apply).lowercased().contains(q)
            }
        } else if selection == "quick", let ids = presets["quick"]?.tweaks["macos"] {
            items = items.filter { ids.contains($0.id) && !applied.contains($0.id) }
        } else if let page = selection, !["backups", "tools-page", "settings", "about", "presets"].contains(page) {
            items = items.filter { $0.ui_category == page }
        }
        return items.sorted { $0.id < $1.id }
    }

    private func apply(_ tweak: Tweak, op: String) {
        guard let engine else { return }
        let result = engine.apply(id: tweak.id, op: op)
        if result.exitCode != 0 {
            errorText = result.stderr.isEmpty ? "error" : result.stderr
        } else {
            errorText = ""
            if op == "apply" { applied.insert(tweak.id) }
            if op == "restore" { applied.remove(tweak.id) }
        }
    }

    private func exportPreset(id: String, ids: [String]) {
        let dest = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Application Support/SuperTweaker/supertweaker-\(id).sh")
        let code = CLI.run(args: ["SuperTweaker", "export", "--preset", id, "--out", dest.path], catalog: CatalogLocator.find())
        errorText = code == 0 ? dest.path : "export failed"
    }

    private func load() {
        let catalog = CatalogLocator.find()
        do {
            let loaded = try Engine(catalogDir: catalog)
            engine = loaded
            presets = try loaded.loadPresets()
            refreshVisibleStatus()
        } catch {
            loadError = error.localizedDescription
        }
    }

    private func refreshVisibleStatus() {
        guard let engine else { return }
        for tweak in filteredTweaks() {
            guard let expected = tweak.check_applied, !expected.isEmpty else { continue }
            let result = engine.apply(id: tweak.id, op: "status")
            if result.stdout.localizedCaseInsensitiveContains(expected) {
                applied.insert(tweak.id)
            } else {
                applied.remove(tweak.id)
            }
        }
    }
}
