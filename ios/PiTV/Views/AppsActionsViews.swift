import PiTVKit
import SwiftUI

/// Material Symbols names from the hub mapped to SF Symbols (architecture.md §9).
enum IconMap {
    static func sf(_ name: String) -> String {
        [
            "smart_display": "play.rectangle.fill", "public": "globe", "movie": "film", "video_library": "play.square.stack",
            "sports_esports": "gamecontroller", "cast": "airplayvideo", "desktop_windows": "desktopcomputer", "sync": "arrow.triangle.2.circlepath",
            "terminal": "terminal", "restart_alt": "arrow.counterclockwise", "headphones": "headphones", "play_arrow": "play.fill",
            "bolt": "bolt.fill", "apps": "square.grid.2x2", "power_settings_new": "power", "tv_off": "tv", "waving_hand": "hand.wave", "warning": "exclamationmark.triangle",
        ][name] ?? "app"
    }
}

struct AppsView: View {
    @Environment(AppModel.self) private var model
    private let columns = [GridItem(.adaptive(minimum: 100), spacing: Theme.Space.m)]

    var body: some View {
        ScrollView {
            LazyVGrid(columns: columns, spacing: Theme.Space.m) {
                ForEach(model.apps) { app in
                    Button { model.launch(app.id) } label: {
                        VStack(spacing: Theme.Space.s) {
                            ZStack(alignment: .topTrailing) {
                                Image(systemName: IconMap.sf(app.icon)).font(.largeTitle).frame(width: 72, height: 72)
                                if app.running { Circle().fill(Theme.ok).frame(width: 10, height: 10).accessibilityLabel("Running") }
                            }
                            Text(app.title).font(.caption).lineLimit(1)
                        }
                        .frame(maxWidth: .infinity, minHeight: 110).background(Theme.surface, in: RoundedRectangle(cornerRadius: 16))
                    }
                    .buttonStyle(.plain)
                    .contextMenu { if app.running { Button("Close", role: .destructive) { model.closeApp(app.id) } } }
                    .accessibilityLabel(app.title + (app.running ? ", running" : ""))
                }
            }.padding(Theme.Space.m)
        }
        .refreshable { await model.refreshLists() }
        .overlay { if model.apps.isEmpty { Text("No apps").foregroundStyle(.secondary) } }
    }
}

struct ActionsView: View {
    @Environment(AppModel.self) private var model
    @State private var confirming: QuickAction?

    var body: some View {
        let groups = Dictionary(grouping: model.actions, by: { $0.group ?? "Actions" })
        List {
            ForEach(groups.keys.sorted(), id: \.self) { g in
                Section(g) {
                    ForEach(groups[g] ?? []) { a in
                        Button {
                            if a.confirm { confirming = a } else { model.run(a) }
                        } label: {
                            HStack {
                                Image(systemName: IconMap.sf(a.icon)).frame(width: 28)
                                Text(a.title)
                                Spacer()
                                if model.runningActions.contains(a.id) { ProgressView() }
                            }.frame(minHeight: Theme.tapTarget)
                        }
                        .disabled(model.runningActions.contains(a.id))
                    }
                }
            }
        }
        .scrollContentBackground(.hidden)
        .confirmationDialog("Run this action?", isPresented: Binding(get: { confirming != nil }, set: { if !$0 { confirming = nil } }), presenting: confirming) { a in
            Button(a.title, role: .destructive) { model.run(a, confirmed: true) }
        }
        .sheet(item: Binding(get: { model.actionOutput }, set: { if $0 == nil { model.clearActionOutput() } })) { f in
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                Text("Exit code \(f.exitCode)").font(Theme.title)
                ScrollView { Text(f.outputTail ?? "").font(.system(.footnote, design: .monospaced)).frame(maxWidth: .infinity, alignment: .leading) }
            }.padding(Theme.Space.m).presentationDetents([.medium])
        }
        .refreshable { await model.refreshLists() }
    }
}

extension ActionFinished: @retroactive Identifiable { public var id: String { runId } }
