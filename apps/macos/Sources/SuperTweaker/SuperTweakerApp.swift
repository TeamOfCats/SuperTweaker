import SwiftUI
import SuperTweakerCore
import AppKit
import Darwin

enum CatalogLocator {
    static func find(privileged: Bool = geteuid() == 0) -> URL {
        let exe = URL(fileURLWithPath: CommandLine.arguments[0]).resolvingSymlinksInPath().deletingLastPathComponent()
        var candidates: [URL] = [
            Bundle.main.resourceURL?.appendingPathComponent("catalog"),
            Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/catalog"),
            exe.appendingPathComponent("catalog"),
        ].compactMap { $0 }
        if !privileged {
            candidates.append(exe.appendingPathComponent("../../catalog"))
            candidates.append(exe.appendingPathComponent("../../../catalog"))
            let cwd = URL(fileURLWithPath: FileManager.default.currentDirectoryPath)
            candidates.append(cwd.appendingPathComponent("catalog"))
        }
        for url in candidates where FileManager.default.fileExists(atPath: url.appendingPathComponent("macos.json").path) {
            return url
        }
        return Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/catalog")
    }
}

@main
struct SuperTweakerApp: App {
    init() {
        if CLI.wantsCLI(CommandLine.arguments) {
            let args = Array(CommandLine.arguments.dropFirst().filter { $0 != "--cli" })
            let result = CoreClient.run(args: ["--os", "macos"] + args)
            if !result.1.isEmpty { fputs(result.1, stdout) }
            if !result.2.isEmpty { fputs(result.2, stderr) }
            exit(result.0)
        }
        if geteuid() == 0 {
            fputs("SuperTweaker must not run as root.\n", stderr)
            exit(1)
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
    case native, compact, contrast
    var id: String { rawValue }
    func title(_ lang: String) -> String {
        switch (self, lang) {
        case (.native, "ru"): return "Нативный"
        case (.native, _): return "Native"
        case (.compact, "ru"): return "Компактный"
        case (.compact, _): return "Compact"
        case (.contrast, "ru"): return "Контрастный"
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
    @State private var mode = UserDefaults.standard.string(forKey: "st.mode") ?? "simple"
    @State private var theme = AppTheme(rawValue: UserDefaults.standard.string(forKey: "st.theme") ?? "native") ?? .native
    @State private var errorText = ""
    @State private var loadError = ""
    @State private var applied: Set<String> = []
    @State private var selectedTweak: Tweak?
    @State private var searchFilter = "all"
    @State private var showApplied = false
    @State private var quickSelected: Set<String> = []
    @State private var presetDraft: String?
    @State private var presetChosen: Set<String> = []
    @FocusState private var searchFocused: Bool

    var body: some View {
        NavigationSplitView {
            sidebar
        } detail: {
            HSplitView {
                VStack(spacing: 0) {
                    detail
                    Divider()
                    TextField(lang == "ru" ? "Поиск по каталогу" : "Search the catalog", text: $query)
                        .textFieldStyle(.roundedBorder)
                        .padding(8)
                        .focused($searchFocused)
                        .accessibilityLabel(lang == "ru" ? "Поиск" : "Search")
                }
            }
        }
        .preferredColorScheme(theme == .contrast ? .dark : nil)
        .tint(accent)
        .onAppear(perform: load)
        .onReceive(NotificationCenter.default.publisher(for: .showAbout)) { _ in
            selection = "about"
        }
        .onChange(of: lang) { value in UserDefaults.standard.set(value, forKey: "st.lang") }
        .onChange(of: theme) { value in UserDefaults.standard.set(value.rawValue, forKey: "st.theme") }
        .onChange(of: mode) { value in UserDefaults.standard.set(value, forKey: "st.mode") }
        .onChange(of: selection) { _ in refreshVisibleStatus() }
        .background(
            Group {
                Button("") { searchFocused = true }.keyboardShortcut("f", modifiers: .command).hidden()
                Button("") { searchFocused = true }.keyboardShortcut("k", modifiers: .command).hidden()
                Button("") { query = ""; searchFocused = false }.keyboardShortcut(.escape, modifiers: []).hidden()
            }
        )
        .sheet(item: $selectedTweak) { tweak in
            VStack(alignment: .leading, spacing: 8) {
                Text(tweak.title.text(lang)).font(.headline)
                Text(tweak.description.text(lang))
                Text(tweak.apply).font(.system(.caption, design: .monospaced)).textSelection(.enabled)
                Text("\(tweak.risk) · \(tweak.id)").foregroundStyle(.secondary)
                Button(lang == "ru" ? "Закрыть" : "Close") { selectedTweak = nil }
            }
            .padding(20)
            .frame(minWidth: 420)
        }
    }

    private var accent: Color {
        switch theme {
        case .native: return .accentColor
        case .compact: return .accentColor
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
        return VStack(spacing: 0) {
            if !query.isEmpty {
                HStack {
                    ForEach(["all", "safe", "restart", "idle"], id: \.self) { key in
                        Button(filterTitle(key)) { searchFilter = key }
                    }
                }
                .padding(.horizontal, 8)
            }
            if selection == "quick" && query.isEmpty {
                quickSetup
            } else if items.isEmpty && !query.isEmpty {
                VStack {
                    Text(lang == "ru" ? "Ничего не найдено" : "Nothing found")
                    Button(lang == "ru" ? "Сбросить поиск" : "Reset search") { query = "" }
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            } else {
                tweakRows(items)
            }
        }
    }

    private func filterTitle(_ key: String) -> String {
        switch key {
        case "safe": return lang == "ru" ? "Безопасные" : "Safe"
        case "restart": return lang == "ru" ? "Нужна перезагрузка" : "Needs reboot"
        case "idle": return lang == "ru" ? "Ещё не применено" : "Not applied"
        default: return lang == "ru" ? "Все" : "All"
        }
    }

    private var quickSetup: some View {
        let ids = presets["quick"]?.tweaks["macos"] ?? []
        let items = ids.compactMap { engine?.tweaks[$0] }
        let appliedItems = items.filter { applied.contains($0.id) }
        let visible = showApplied ? items : items.filter { !applied.contains($0.id) }
        return VStack(alignment: .leading) {
            Toggle((lang == "ru" ? "Показать применённые (" : "Show applied (") + "\(appliedItems.count))", isOn: $showApplied)
            if visible.isEmpty {
                Text(lang == "ru" ? "Все пункты быстрой настройки уже применены" : "Every quick-setup item is already applied")
            }
            List(visible) { tweak in
                Toggle(tweak.title.text(lang), isOn: Binding(
                    get: { quickSelected.contains(tweak.id) },
                    set: { on in if on { quickSelected.insert(tweak.id) } else { quickSelected.remove(tweak.id) } }
                ))
                .disabled(applied.contains(tweak.id))
            }
            Button((lang == "ru" ? "Применить выбранные (" : "Apply selected (") + "\(quickSelected.count))") {
                applyMany(Array(quickSelected))
            }
            .disabled(quickSelected.isEmpty)
        }
        .padding(12)
    }

    private func tweakRows(_ items: [Tweak]) -> some View {
        List(items) { tweak in
            HStack(alignment: .top, spacing: 12) {
                VStack(alignment: .leading, spacing: 3) {
                    Text(tweak.title.text(lang)).font(theme == .compact ? .system(.callout) : .body)
                }
                Spacer()
                if tweak.control_type == "info" {
                    Text(lang == "ru" ? "Справка" : "Info").foregroundStyle(.secondary)
                } else if tweak.control_type == "action" || !tweak.reversible {
                    Button(lang == "ru" ? "Выполнить" : "Run") { apply(tweak, op: "apply") }
                } else {
                    Toggle(tweak.title.text(lang), isOn: Binding(
                        get: { applied.contains(tweak.id) },
                        set: { on in
                            apply(tweak, op: on ? "apply" : "restore")
                        }
                    ))
                    .toggleStyle(.switch)
                    .labelsHidden()
                    .accessibilityLabel(tweak.title.text(lang))
                    Button {
                        selectedTweak = tweak
                    } label: {
                        Image(systemName: "questionmark.circle")
                    }
                    .buttonStyle(.borderless)
                    .help(tweak.description.text(lang))
                    .accessibilityLabel(lang == "ru" ? "Подробнее" : "Details")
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
        .background(Color.clear)
    }

    private var presetsView: some View {
        List(["video", "gaming", "streaming", "dev", "privacy", "battery", "audio"], id: \.self) { id in
            if let preset = presets[id] {
                let ids = preset.tweaks["macos"] ?? []
                VStack(alignment: .leading, spacing: 6) {
                    Text(preset.title.text(lang)).font(.headline)
                    Text("\(preset.summary.text(lang)) · \(ids.count) · \(ids.filter { applied.contains($0) }.count) \(lang == "ru" ? "уже применено" : "already applied")").foregroundStyle(.secondary)
                    HStack {
                        Button(lang == "ru" ? "Показать команды" : "Show commands") {
                            errorText = ids.compactMap { engine?.tweaks[$0]?.apply }.joined(separator: "\n")
                        }
                        Button(lang == "ru" ? "Экспорт скрипта" : "Export script") {
                            exportPreset(id: id, ids: ids)
                        }
                        Button(lang == "ru" ? "Состав" : "Details") {
                            presetChosen = Set(ids.filter { !applied.contains($0) && engine?.tweaks[$0]?.risk != "experimental" && engine?.tweaks[$0]?.manual_only != true })
                            presetDraft = id
                        }
                        Button(lang == "ru" ? "Применить" : "Apply") {
                            presetChosen = Set(ids.filter { !applied.contains($0) && engine?.tweaks[$0]?.risk != "experimental" && engine?.tweaks[$0]?.manual_only != true })
                            presetDraft = id
                        }
                    }
                }
                .padding(.vertical, 6)
            }
        }
        .sheet(isPresented: Binding(get: { presetDraft != nil }, set: { if !$0 { presetDraft = nil } })) {
            let ids = presets[presetDraft ?? ""]?.tweaks["macos"] ?? []
            VStack(alignment: .leading) {
                Text(lang == "ru" ? "Состав подборки" : "Collection contents").font(.headline)
                ForEach(ids, id: \.self) { tweakId in
                    if let tweak = engine?.tweaks[tweakId] {
                        let conflict = (tweak.conflicts_with ?? []).first { applied.contains($0) || ids.contains($0) && $0 != tweakId }
                        Toggle(tweak.title.text(lang) + (applied.contains(tweakId) ? (lang == "ru" ? " · применено" : " · applied") : "") + (conflict == nil ? "" : " · " + conflict!), isOn: Binding(
                            get: { presetChosen.contains(tweakId) },
                            set: { on in if on { presetChosen.insert(tweakId) } else { presetChosen.remove(tweakId) } }
                        ))
                        .disabled(applied.contains(tweakId))
                    }
                }
                HStack {
                    Button(lang == "ru" ? "Отмена" : "Cancel") { presetDraft = nil }
                    Button(lang == "ru" ? "Применить" : "Apply") {
                        applyMany(Array(presetChosen))
                        presetDraft = nil
                    }
                }
            }
            .padding(20)
            .frame(minWidth: 460, minHeight: 320)
        }
    }

    private var settings: some View {
        Form {
            Picker(lang == "ru" ? "Язык" : "Language", selection: $lang) {
                Text("Русский").tag("ru")
                Text("English").tag("en")
                Text("Беларуская").tag("be")
                Text("Українська").tag("uk")
                Text("ქართული").tag("ka")
                Text("Қазақша").tag("kk")
                Text("Lietuvių").tag("lt")
                Text("Eesti").tag("et")
                Text("Polski").tag("pl")
                Text("Монгол").tag("mn")
                Text("简体中文").tag("zh-Hans")
            }
            Picker(lang == "ru" ? "Режим" : "Mode", selection: $mode) {
                Text(lang == "ru" ? "Простой" : "Simple").tag("simple")
                Text(lang == "ru" ? "Эксперт" : "Expert").tag("expert")
            }
            Picker(lang == "ru" ? "Оформление" : "Appearance", selection: $theme) {
                ForEach(AppTheme.allCases) { item in
                    Text(item.title(lang)).tag(item)
                }
            }
            Text(lang == "ru" ? "Издание: нативное SwiftUI" : "Edition: native SwiftUI")
                .foregroundStyle(.secondary)
            Text(lang == "ru"
                 ? "По умолчанию остаётся нативный вид macOS. Остальные темы необязательны."
                 : "The default look stays native macOS. Other themes are optional.")
                .foregroundStyle(.secondary)
        }
        .padding()
    }

    private var snapshotURL: URL {
        FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/SuperTweaker/baseline.json")
    }

    private func snapshotPayload() -> [String: Any]? {
        guard let data = try? Data(contentsOf: snapshotURL) else { return nil }
        return (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
    }

    private func snapshotIds() -> [String] {
        if let tweaks = snapshotPayload()?["tweaks"] as? [String: Any] {
            return tweaks.keys.filter { engine?.tweaks[$0]?.reversible == true }.sorted()
        }
        return applied.filter { engine?.tweaks[$0]?.reversible == true }
    }

    private var snapshotContents: some View {
        VStack(alignment: .leading, spacing: 4) {
            if let json = snapshotPayload() {
                Text((lang == "ru" ? "Дата: " : "Date: ") + String(describing: json["created"] ?? ""))
                if let tweaks = json["tweaks"] as? [String: Any] {
                    ForEach(Array(tweaks.keys).sorted(), id: \.self) { key in
                        Text(key).font(.system(.caption, design: .monospaced))
                    }
                }
            }
        }
    }

    private var backups: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(lang == "ru" ? "Резервные копии" : "Backups").font(.title2)
            Text("~/Library/Application Support/SuperTweaker")
                .font(.system(.body, design: .monospaced))
            snapshotContents
            Button(lang == "ru" ? "Открыть папку данных" : "Open data folder") {
                let url = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/SuperTweaker")
                NSWorkspace.shared.open(url)
            }
            Button(lang == "ru" ? "Восстановить" : "Restore") {
                let ids = snapshotIds()
                let adminIds = ids.filter { engine?.tweaks[$0]?.requires_admin == true }
                let userIds = ids.filter { engine?.tweaks[$0]?.requires_admin != true }
                if !adminIds.isEmpty {
                    let alert = NSAlert()
                    alert.messageText = lang == "ru" ? "Нужны права администратора" : "Administrator rights required"
                    alert.informativeText = lang == "ru"
                        ? "Откат системных твиков запросит пароль администратора."
                        : "Restoring system tweaks will ask for an administrator password."
                    alert.addButton(withTitle: lang == "ru" ? "Запросить права" : "Request rights")
                    alert.addButton(withTitle: lang == "ru" ? "Отмена" : "Cancel")
                    if alert.runModal() != .alertFirstButtonReturn { return }
                }
                Task.detached {
                    for id in userIds {
                        let result = CoreClient.apply(id: id, op: "restore")
                        if result.exitCode != 0 {
                            await MainActor.run { errorText = result.stderr }
                        }
                    }
                    if !adminIds.isEmpty {
                        let result = CoreClient.elevate(ids: Array(adminIds), op: "restore")
                        if result.exitCode != 0 {
                            await MainActor.run { errorText = result.stderr.isEmpty ? "restore failed" : result.stderr }
                        }
                    }
                    await MainActor.run { refreshVisibleStatus() }
                }
            }
            Button(lang == "ru" ? "Удалить" : "Delete") {
                let url = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/SuperTweaker/baseline.json")
                if let data = try? Data(contentsOf: url),
                   let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                   (json["protected"] as? Bool) != false {
                    errorText = lang == "ru" ? "Защищённый снимок нельзя удалить" : "The protected snapshot cannot be deleted"
                    return
                }
                try? FileManager.default.removeItem(at: url)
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
            Text((lang == "ru" ? "Версия " : "Version ") + "5.0.0").foregroundStyle(.secondary)
            Text(ProcessInfo.processInfo.operatingSystemVersionString).foregroundStyle(.secondary)
            Button(lang == "ru" ? "Копировать сведения о системе" : "Copy system info") {
                NSPasteboard.general.clearContents()
                NSPasteboard.general.setString("SuperTweaker 5.0.0\n\(ProcessInfo.processInfo.operatingSystemVersionString)\nlang=\(lang)", forType: .string)
            }
            Text(lang == "ru"
                 ? "Спасибо Марку Аддерли (Mark Adderly), автору MakuTweaker. SuperTweaker вдохновлён MakuTweaker. Марк лично разрешил использовать идеи и наработки MakuTweaker."
                 : "Thanks to Mark Adderly, the author of MakuTweaker. SuperTweaker is inspired by MakuTweaker. Mark personally gave permission to use MakuTweaker's ideas and work.")
            Link(lang == "ru" ? "MakuTweaker на GitHub" : "MakuTweaker on GitHub", destination: URL(string: "https://github.com/MarkAdderly/MakuTweaker")!)
            Text("MIT License\n\nPermission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the \"Software\"), to deal in the Software without restriction.")
                .font(.caption)
            Link(lang == "ru" ? "Сообщить о проблеме" : "Report an issue", destination: URL(string: "https://github.com/TeamOfCats/SuperTweaker/issues")!)
            Text(lang == "ru" ? "Нативное издание SwiftUI" : "Native SwiftUI edition")
            Text(lang == "ru" ? "Проект: github.com/TeamOfCats/SuperTweaker · MIT" : "Project: github.com/TeamOfCats/SuperTweaker · MIT")
            Text(lang == "ru" ? "Библиотеки: SwiftUI, AppKit" : "Libraries: SwiftUI, AppKit")
            Text("CLI: SuperTweaker list | apply | revert | preset | export --dry-run").font(.caption).foregroundStyle(.secondary)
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
                ($0.id + $0.title.ru + $0.title.en + $0.description.ru + $0.description.en + $0.apply).lowercased().contains(q)
            }
        } else if selection == "quick", let ids = presets["quick"]?.tweaks["macos"] {
            items = items.filter { ids.contains($0.id) }
        } else if let page = selection, !["backups", "tools-page", "settings", "about", "presets"].contains(page) {
            items = items.filter { $0.ui_category == page }
        }
        if !query.isEmpty {
            if searchFilter == "safe" { items = items.filter { $0.risk == "safe" } }
            if searchFilter == "restart" { items = items.filter { $0.requires_restart != "none" } }
            if searchFilter == "idle" { items = items.filter { !applied.contains($0.id) } }
        }
        return items.sorted { $0.id < $1.id }
    }

    private func confirmChanges(_ tweaks: [Tweak]) -> Bool {
        let alert = NSAlert()
        alert.messageText = lang == "ru" ? "Что изменится" : "What will change"
        alert.informativeText = tweaks.map { tweak in
            let restart = tweak.requires_restart
            let irreversible = tweak.reversible ? "" : (lang == "ru" ? " · необратимо" : " · irreversible")
            return "\(tweak.title.text(lang))\nБыло → Станет\n\(tweak.apply)\n\(tweak.risk) · \(restart)\(irreversible)"
        }.joined(separator: "\n\n")
        alert.addButton(withTitle: lang == "ru" ? "Применить" : "Apply")
        alert.addButton(withTitle: lang == "ru" ? "Отмена" : "Cancel")
        return alert.runModal() == .alertFirstButtonReturn
    }

    private func applyMany(_ ids: [String]) {
        guard let engine else { return }
        let chosen = ids.compactMap { engine.tweaks[$0] }
        if !confirmChanges(chosen) { return }
        let admin = chosen.filter { $0.requires_admin == true }
        if !admin.isEmpty {
            let alert = NSAlert()
            alert.messageText = lang == "ru"
                ? "Нужны права администратора для \(admin.count) из \(chosen.count) выбранных твиков"
                : "Administrator rights are needed for \(admin.count) of \(chosen.count) selected tweaks"
            alert.informativeText = admin.map { $0.title.text(lang) + "\n" + $0.apply }.joined(separator: "\n\n")
            alert.addButton(withTitle: lang == "ru" ? "Запросить права" : "Request rights")
            alert.addButton(withTitle: lang == "ru" ? "Только без прав" : "User tweaks only")
            alert.addButton(withTitle: lang == "ru" ? "Отмена" : "Cancel")
            let response = alert.runModal()
            if response == .alertThirdButtonReturn { return }
            if response == .alertSecondButtonReturn {
                for tweak in chosen where tweak.requires_admin != true { apply(tweak, op: "apply") }
                return
            }
        }
        let adminIds = chosen.filter { $0.requires_admin == true }.map(\.id)
        let userIds = chosen.filter { $0.requires_admin != true }.map(\.id)
        var failed = ""
        for id in userIds {
            let result = CoreClient.apply(id: id, op: "apply")
            if result.exitCode != 0 { failed = result.stderr.isEmpty ? "error" : result.stderr }
        }
        if !adminIds.isEmpty {
            let result = CoreClient.elevate(ids: adminIds, op: "apply")
            if result.exitCode != 0 { failed = result.stderr.isEmpty ? "error" : result.stderr }
        }
        if !failed.isEmpty {
            errorText = failed
        } else {
            errorText = ""
            refreshVisibleStatus()
        }
    }

    private func apply(_ tweak: Tweak, op: String) {
        guard let engine else { return }
        if op == "apply" && tweak.manual_only == true {
            let alert = NSAlert()
            alert.messageText = tweak.title.text(lang)
            alert.informativeText = tweak.description.text(lang) + "\n\n" + tweak.apply
            alert.addButton(withTitle: lang == "ru" ? "Применить" : "Apply")
            alert.addButton(withTitle: lang == "ru" ? "Отмена" : "Cancel")
            if alert.runModal() != .alertFirstButtonReturn { return }
        }
        if op == "apply" && tweak.requires_admin == true {
            applyMany([tweak.id])
            return
        }
        if op == "apply" && !confirmChanges([tweak]) { return }
        let result: CommandResult
        if tweak.requires_admin == true {
            result = CoreClient.elevate(ids: [tweak.id], op: op)
        } else {
            result = CoreClient.apply(id: tweak.id, op: op)
        }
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
        let result = CoreClient.run(args: ["--os", "macos", "export", "--preset", id, "--out", dest.path])
        errorText = result.0 == 0 ? dest.path : (result.2.isEmpty ? "export failed" : result.2)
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
        let ids = filteredTweaks().map(\.id)
        Task.detached {
            let statuses = CoreClient.statusMany(ids: ids)
            await MainActor.run {
                for id in ids {
                    if statuses[id] == "applied" {
                        applied.insert(id)
                    } else {
                        applied.remove(id)
                    }
                }
            }
        }
    }
}
