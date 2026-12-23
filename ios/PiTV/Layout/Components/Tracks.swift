import PiTVKit
import SwiftUI

// MARK: tracks (E13-S11)

/// The video plays in a web page on the TV, not in the TV player.
struct InBrowserBadge: View {
    var body: some View {
        Text("In browser").font(.caption2.weight(.semibold)).padding(.horizontal, 8).padding(.vertical, 2)
            .background(Theme.accentFill, in: Capsule()).foregroundStyle(Theme.accentText)
            .accessibilityIdentifier("in-browser")
    }
}

/// Season, episode, subtitles, audio and quality menus when the player has them, subtitle settings, and "Full screen" for a video
/// in a web page.
struct PlayerExtras: View {
    @Environment(AppModel.self) private var model
    let playback: PlaybackState

    var body: some View {
        let menus = TrackMenus.make(playback)
        if !menus.isEmpty || playback.page != nil || playback.subtitleStyle != nil {
            VStack(spacing: 10) {
                row(menus.filter { $0.kind == .season || $0.kind == .episode }) // a series
                row(menus.filter { $0.kind != .season && $0.kind != .episode })
                if let style = playback.subtitleStyle { SubtitleSettings(style: style) }
                if let page = playback.page {
                    Toggle("Full screen", isOn: Binding(get: { page.fill }, set: { model.setFill($0) }))
                        .font(.subheadline.weight(.medium)).padding(.horizontal, 14).frame(minHeight: Theme.tapTarget)
                        .background(Theme.surface, in: RoundedRectangle(cornerRadius: 16))
                        .accessibilityIdentifier("fill-screen")
                }
            }
        }
    }

    @ViewBuilder private func row(_ menus: [TrackMenu]) -> some View {
        if !menus.isEmpty {
            HStack(spacing: 8) {
                ForEach(menus) { menu in TrackMenuButton(menu: menu) { model.selectTrack(menu.kind, $0) }.equatable() }
            }
        }
    }
}

/// Size, height, delay and colors of the subtitles, folded away until asked for.
private struct SubtitleSettings: View {
    @Environment(AppModel.self) private var model
    let style: SubtitleStyle
    @State private var open = false

    var body: some View {
        DisclosureGroup(isExpanded: $open) {
            VStack(spacing: 8) {
                stepper("Size", "size", "\(style.size) %") { .number(Double(style.stepped(size: $0))) }
                stepper("Height", "lift", "\(style.lift)") { .number(Double(style.stepped(lift: $0))) }
                stepper("Delay", "delay", style.delayText) { .number(style.stepped(delay: $0)) }
                Picker("Background", selection: Binding(get: { style.background }, set: { model.setSubtitleStyle(["background": .string($0)]) })) {
                    Text("Default").tag("default")
                    Text("Box").tag("on")
                    Text("No box").tag("off")
                }
                .pickerStyle(.segmented).accessibilityIdentifier("subtitle-background")
                Toggle("Yellow text", isOn: Binding(get: { style.yellow }, set: { model.setSubtitleStyle(["yellow": .bool($0)]) }))
                    .frame(minHeight: Theme.tapTarget).accessibilityIdentifier("subtitle-yellow")
                Button("Reset") { model.setSubtitleStyle(["reset": .bool(true)]) }
                    .frame(maxWidth: .infinity, minHeight: Theme.tapTarget).accessibilityIdentifier("subtitle-reset")
            }
            .padding(.top, 8)
        } label: {
            Label("Subtitle settings", systemImage: "textformat.size").font(.subheadline.weight(.medium))
                .foregroundStyle(Color.primary).frame(minHeight: Theme.tapTarget)
        }
        .padding(.horizontal, 14).padding(.vertical, 2)
        .background(Theme.surface, in: RoundedRectangle(cornerRadius: 16))
    }

    private func stepper(_ title: String, _ field: String, _ value: String, _ next: @escaping (Int) -> JSONValue) -> some View {
        HStack(spacing: 8) {
            Text(title).font(.subheadline)
            Spacer()
            step("minus", "\(title) down", "subtitle-\(field)-down") { model.setSubtitleStyle([field: next(-1)]) }
            Text(value).font(.subheadline.monospacedDigit()).frame(minWidth: 62).accessibilityIdentifier("subtitle-\(field)-value")
            step("plus", "\(title) up", "subtitle-\(field)-up") { model.setSubtitleStyle([field: next(1)]) }
        }
    }

    private func step(_ icon: String, _ label: String, _ id: String, _ action: @escaping () -> Void) -> some View {
        Button {
            Haptics.tap(.light)
            action()
        } label: {
            Image(systemName: icon).frame(width: Theme.tapTarget, height: Theme.tapTarget)
                .background(Theme.surfaceHigh, in: Circle()).contentShape(Circle())
        }
        .buttonStyle(PressStyle()).accessibilityLabel(label).accessibilityIdentifier(id)
    }
}

/// One menu. It is equal while its entries are, so the position updates (one a second while playing) do not rebuild a menu
/// that is open: a tap on an entry during a rebuild was lost.
private struct TrackMenuButton: View, Equatable {
    let menu: TrackMenu
    let select: (String?) -> Void

    nonisolated static func == (a: Self, b: Self) -> Bool { a.menu == b.menu }

    var body: some View {
        Menu {
            Picker(menu.title, selection: Binding<String?>(get: { menu.entries.first(where: \.selected)?.id }, set: { select($0) })) {
                ForEach(menu.entries, id: \.id) { Text($0.label).tag($0.id) }
            }
        } label: {
            Label(menu.title, systemImage: icon).font(.subheadline.weight(.medium)).lineLimit(1)
                .frame(maxWidth: .infinity, minHeight: Theme.tapTarget)
                .background(Theme.surface, in: Capsule()).foregroundStyle(Color.primary)
        }
        .accessibilityLabel(menu.title)
        .accessibilityIdentifier("track-menu-\(menu.kind.rawValue)")
    }

    private var icon: String {
        switch menu.kind {
        case .subtitles: "captions.bubble"
        case .audio: "waveform"
        case .quality: "sparkles.tv"
        case .season: "square.stack"
        case .episode: "list.number"
        }
    }
}
