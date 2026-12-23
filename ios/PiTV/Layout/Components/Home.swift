import PiTVKit
import SwiftUI

/// Colors for an app's icon badge, by the icon name the hub gives it.
enum AppBadge {
    static func colors(for icon: String) -> (fg: Color, bg: Color) {
        switch icon {
        case "smart_display", "play_arrow", "movie", "video_library":
            (Color(red: 1.0, green: 0.54, blue: 0.54), Color(red: 0.23, green: 0.12, blue: 0.15))
        case "public", "cast":
            (Theme.accentText, Color(red: 0.12, green: 0.18, blue: 0.29))
        case "desktop_windows", "terminal":
            (Color(red: 0.43, green: 0.85, blue: 0.77), Color(red: 0.09, green: 0.21, blue: 0.19))
        default:
            (Theme.accentText, Theme.accentFill)
        }
    }
}

struct AppTilesView: View {
    @Environment(AppModel.self) private var model
    var columns = 3
    var onLaunch: (() -> Void)?

    var body: some View {
        LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 10), count: columns), spacing: 10) {
            ForEach(model.apps) { app in
                Button {
                    Haptics.tap(.medium)
                    model.launch(app.id)
                    onLaunch?()
                } label: { tile(icon: IconMap.sf(app.icon), badge: AppBadge.colors(for: app.icon), title: app.title, running: app.running) }
                .buttonStyle(PressStyle())
                .contextMenu { if app.running { Button("Close", role: .destructive) { model.closeApp(app.id) } } }
                .accessibilityLabel(app.title + (app.running ? ", running" : ""))
                .accessibilityIdentifier("app-\(app.id)")
            }
            // Leaving the launcher must always be possible (FR-TV-05), even if apps.yaml has no Desktop entry.
            if !model.apps.contains(where: { $0.id == "desktop" }) {
                Button {
                    Haptics.tap(.medium)
                    model.nav("desktop")
                    onLaunch?()
                } label: { tile(icon: "desktopcomputer", badge: AppBadge.colors(for: "desktop_windows"), title: "Desktop", running: false) }
                .buttonStyle(PressStyle())
                .accessibilityIdentifier("app-desktop")
            }
        }
    }

    private func tile(icon: String, badge: (fg: Color, bg: Color), title: String, running: Bool) -> some View {
        VStack(spacing: 6) {
            Image(systemName: icon).font(.title3).foregroundStyle(badge.fg)
                .frame(width: 44, height: 44).background(badge.bg, in: RoundedRectangle(cornerRadius: 12))
            Text(title).font(.footnote.weight(.semibold)).lineLimit(1)
            if running {
                HStack(spacing: 4) { Circle().fill(Theme.ok).frame(width: 6, height: 6); Text("Running") }
                    .font(.caption2).foregroundStyle(Theme.ok)
            }
        }
        .frame(maxWidth: .infinity, minHeight: 96)
        .background(Theme.surface, in: RoundedRectangle(cornerRadius: 18))
        .contentShape(RoundedRectangle(cornerRadius: 18))
    }
}

/// TV power, input, audio output and AirPlay: the things that used to live in the Settings sheet.
struct TVTilesView: View {
    @Environment(AppModel.self) private var model
    @State private var sinks: [AudioSink] = []

    private var tv: TvState? { model.hubState?.tv }
    private var airplay: MirroringState.Airplay? { model.hubState?.mirroring.airplay }

    var body: some View {
        LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 10), count: 2), spacing: 10) {
            if model.tvControl == .cec {
                tile(TileSpec(icon: "power", title: "TV", detail: tvDetail, active: model.tvIsOn, id: "tile-tv")) { model.toggleTV() }
                tile(TileSpec(icon: "rectangle.on.rectangle", title: "Input", detail: inputDetail, active: false, id: "tile-input")) {
                    model.tv("activate_input")
                }
            }
            outputTile
            tile(TileSpec(icon: "airplayvideo", title: "AirPlay", detail: airplayDetail, active: airplay?.enabled == true, id: "tile-airplay")) {
                model.setAirPlay(!(airplay?.enabled ?? false))
            }
        }
        .task { sinks = await model.loadSinks() }
        .onChange(of: model.isConnected) { _, up in if up { Task { sinks = await model.loadSinks() } } }
    }

    private var inputDetail: String { tv?.activeSource == true ? "Pi TV is active" : "Switch TV to Pi" }

    private var tvDetail: String {
        guard let tv else { return "Unknown" }
        if !tv.cecAvailable { return "No HDMI-CEC" }
        return model.tvIsOn ? "On" : "Standby"
    }

    private var airplayDetail: String {
        guard let a = airplay else { return "Unknown" }
        if a.active { return "Mirroring" + (a.client.map { " from \($0)" } ?? "") }
        return a.enabled ? "Receiver on" : "Off"
    }

    private var outputName: String { sinks.first(where: \.isDefault)?.name ?? model.hubState?.volume.sink?.name ?? "HDMI" }

    private var outputTile: some View {
        OutputMenu(sinks: sinks, name: outputName) { s in
            Task { await model.setSink(s.id); sinks = await model.loadSinks() }
        } face: { tileLabel(icon: "speaker.wave.2", title: "Output", detail: outputName, active: false, chevron: true) }
        .equatable()
        .disabled(sinks.isEmpty)
        .accessibilityLabel("Audio output").accessibilityValue(outputName).accessibilityIdentifier("tile-output")
    }

    private struct TileSpec {
        let icon: String, title: String, detail: String, active: Bool, id: String
    }

    private func tile(_ spec: TileSpec, _ action: @escaping () -> Void) -> some View {
        Button {
            Haptics.tap(.medium)
            action()
        } label: { tileLabel(icon: spec.icon, title: spec.title, detail: spec.detail, active: spec.active, chevron: false) }
        .buttonStyle(PressStyle())
        .accessibilityLabel(spec.title).accessibilityValue(spec.detail).accessibilityIdentifier(spec.id)
        .accessibilityAddTraits(spec.active ? .isSelected : [])
    }

    private func tileLabel(icon: String, title: String, detail: String, active: Bool, chevron: Bool) -> some View {
        HStack(spacing: 12) {
            Image(systemName: icon).font(.body.weight(.semibold))
            VStack(alignment: .leading, spacing: 1) {
                Text(title).font(.subheadline.weight(.semibold))
                Text(detail).font(.caption.weight(.medium)).lineLimit(1)
                    .foregroundStyle(active ? Color.black.opacity(0.7) : Theme.textSecondary)
            }
            Spacer(minLength: 0)
            if chevron { Image(systemName: "chevron.up.chevron.down").font(.caption2).foregroundStyle(Theme.textTertiary) }
        }
        .padding(.horizontal, 14).frame(maxWidth: .infinity, minHeight: 62, alignment: .leading)
        .foregroundStyle(active ? Color(red: 0.04, green: 0.08, blue: 0.15) : Color.primary)
        .background(active ? Theme.accent : Theme.surface, in: RoundedRectangle(cornerRadius: 20))
        .contentShape(RoundedRectangle(cornerRadius: 20))
    }
}

/// Equal while its entries are, so the position updates of a playing video do not rebuild the menu while it is open.
private struct OutputMenu<Face: View>: View, Equatable {
    let sinks: [AudioSink]
    let name: String
    let choose: (AudioSink) -> Void
    @ViewBuilder let face: () -> Face

    nonisolated static func == (a: Self, b: Self) -> Bool { a.sinks == b.sinks && a.name == b.name }

    var body: some View {
        Menu {
            ForEach(sinks) { s in
                Button { choose(s) } label: {
                    if s.isDefault { Label(s.name, systemImage: "checkmark") } else { Text(s.name) }
                }
            }
        } label: { face() }
    }
}

/// Quick actions from `actions.yaml`. Risky ones say so and ask before running.
struct ActionTilesView: View {
    @Environment(AppModel.self) private var model
    @State private var confirming: QuickAction?

    private var confirmingBinding: Binding<Bool> { Binding(get: { confirming != nil }, set: { if !$0 { confirming = nil } }) }

    private var visible: [QuickAction] { QuickActionList.visible(model.actions) }

    var body: some View {
        Group {
            if visible.isEmpty {
                Text("No actions yet").font(.subheadline).foregroundStyle(Theme.textSecondary).frame(maxWidth: .infinity, minHeight: 60)
            } else {
                LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 10), count: 2), spacing: 10) {
                    ForEach(visible) { a in
                        Button {
                            Haptics.tap(.medium)
                            if a.confirm { confirming = a } else { model.run(a) }
                        } label: {
                            HStack(spacing: 10) {
                                Image(systemName: a.confirm ? "exclamationmark.triangle" : IconMap.sf(a.icon))
                                    .foregroundStyle(a.confirm ? Theme.warn : Theme.accentText)
                                VStack(alignment: .leading, spacing: 0) {
                                    Text(a.title).font(.subheadline.weight(.medium)).lineLimit(1)
                                    if a.confirm { Text("Asks first").font(.caption2).foregroundStyle(Theme.warn) }
                                }
                                Spacer(minLength: 0)
                                if model.runningActions.contains(a.id) { ProgressView() }
                            }
                            .padding(.horizontal, 14).frame(maxWidth: .infinity, minHeight: 52, alignment: .leading)
                            .background(Theme.surface, in: RoundedRectangle(cornerRadius: 16))
                            .overlay { if a.confirm { RoundedRectangle(cornerRadius: 16).strokeBorder(Theme.warn.opacity(0.35), lineWidth: 1) } }
                            .contentShape(RoundedRectangle(cornerRadius: 16))
                        }
                        .buttonStyle(PressStyle())
                        .disabled(model.runningActions.contains(a.id))
                        .accessibilityIdentifier("action-\(a.id)")
                    }
                }
            }
        }
        .confirmationDialog("Run this action?", isPresented: confirmingBinding, presenting: confirming) { a in
            Button(a.title, role: .destructive) { model.run(a, confirmed: true) }
        }
        .actionOutputSheet()
    }
}

extension View {
    /// Shows what an action with `output: sheet` printed. `enabled` is for a view that can sit behind another sheet.
    func actionOutputSheet(enabled: Bool = true) -> some View { modifier(ActionOutputSheet(enabled: enabled)) }
}

private struct ActionOutputSheet: ViewModifier {
    @Environment(AppModel.self) private var model
    let enabled: Bool

    func body(content: Content) -> some View {
        content.sheet(item: Binding(get: { enabled ? model.actionOutput : nil }, set: { if $0 == nil { model.clearActionOutput() } })) { f in
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                Text("Exit code \(f.exitCode)").font(Theme.title)
                ScrollView { Text(f.outputTail ?? "").font(.system(.footnote, design: .monospaced)).frame(maxWidth: .infinity, alignment: .leading) }
            }.padding(Theme.Space.m).presentationDetents([.medium])
        }
    }
}

/// Restart hub, reboot, shut down: hold to confirm.
struct PowerSection: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 10) {
                HoldToConfirmButton(title: "Restart hub") { model.system("restart_hub") }
                HoldToConfirmButton(title: "Reboot Pi") { model.system("reboot") }
                HoldToConfirmButton(title: "Shut down") { model.system("shutdown") }
            }
            Text("Press and hold to confirm.").font(.caption).foregroundStyle(Theme.textTertiary)
        }
    }
}

enum ControlSection: String, CaseIterable, Identifiable {
    case apps, tv, actions, power
    var id: String { rawValue }
    var title: String {
        switch self {
        case .apps: "Apps"
        case .tv: "TV and audio"
        case .actions: "Quick actions"
        case .power: "Power"
        }
    }
}

/// Apps, TV and audio, quick actions, power: the "everything else" of the remote.
struct ControlSections: View {
    var showPower = true
    var onLaunch: (() -> Void)?

    var body: some View {
        VStack(alignment: .leading, spacing: 22) {
            section(.apps) { AppTilesView(onLaunch: onLaunch) }
            section(.tv) { TVTilesView() }
            section(.actions) { ActionTilesView() }
            if showPower { section(.power) { PowerSection() } }
        }
    }

    private func section<C: View>(_ s: ControlSection, @ViewBuilder _ content: () -> C) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            SectionLabel(s.title)
            content()
        }
        .id(s)
    }
}

/// Concept A's sheet: opens at the section whose dock button you pressed.
struct ControlSheet: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    var initial: ControlSection

    var body: some View {
        NavigationStack {
            ScrollViewReader { proxy in
                ScrollView {
                    ControlSections(onLaunch: { dismiss() }).padding(Theme.Space.m)
                }
                .onAppear { DispatchQueue.main.async { proxy.scrollTo(initial, anchor: .top) } }
            }
            .background(Theme.background)
            .navigationTitle(model.current?.name ?? "Pi TV").navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .topBarTrailing) { Button("Done") { dismiss() } } }
        }
        .presentationDetents([.large])
    }
}

/// Control center's Home: TV, volume, apps, actions, system. A tab in Concept C, a sheet in Concept D.
struct ControlCenterSections: View {
    @Environment(AppModel.self) private var model
    var onLaunch: (() -> Void)?
    @State private var showSystem = false
    @State private var systemSummary = SystemStatusRows.summary(nil)

    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            TVTilesView()
            VolumeBar()
            VStack(alignment: .leading, spacing: 10) { SectionLabel("Apps"); AppTilesView(onLaunch: onLaunch) }
            VStack(alignment: .leading, spacing: 10) { SectionLabel("Quick actions"); ActionTilesView() }
            systemRow
        }
        .gatedByConnection()
        .task { systemSummary = SystemStatusRows.summary(try? await model.http?.systemStatus()) }
        .sheet(isPresented: $showSystem) { SystemSheet() }
    }

    private var systemRow: some View {
        Button { showSystem = true } label: {
            HStack(spacing: 12) {
                Image(systemName: "thermometer.medium").foregroundStyle(Theme.textSecondary)
                VStack(alignment: .leading, spacing: 1) {
                    Text("System").font(.subheadline.weight(.semibold))
                    Text(systemSummary).font(.caption).foregroundStyle(Theme.textSecondary)
                }
                Spacer()
                Image(systemName: "chevron.right").font(.footnote.weight(.semibold)).foregroundStyle(Theme.textTertiary)
            }
            .padding(.horizontal, 14).frame(minHeight: 56).background(Theme.surface.opacity(0.7), in: RoundedRectangle(cornerRadius: 16))
            .overlay(RoundedRectangle(cornerRadius: 16).strokeBorder(Theme.border, lineWidth: 1)).contentShape(Rectangle())
        }
        .buttonStyle(PressStyle()).accessibilityIdentifier("system-row")
    }
}

/// Concept D's control center: opens half way, pull up for the rest.
struct ControlCenterSheet: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            ScrollView {
                ControlCenterSections(onLaunch: { dismiss() }).padding(.horizontal, 20).padding(.vertical, 8)
            }
            .scrollIndicators(.hidden)
            .refreshable { await model.refreshLists() }
            .background(Theme.background)
            .navigationTitle(model.current?.name ?? "Pi TV").navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .topBarTrailing) { Button("Done") { dismiss() } } }
        }
        .presentationDetents([.medium, .large])
    }
}
