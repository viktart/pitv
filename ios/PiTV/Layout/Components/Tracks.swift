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

/// Subtitles, audio and quality menus when the player has them, and "Fill screen" for a video in a web page.
struct PlayerExtras: View {
    @Environment(AppModel.self) private var model
    let playback: PlaybackState

    var body: some View {
        let menus = TrackMenus.make(playback)
        if !menus.isEmpty || playback.page != nil {
            VStack(spacing: 10) {
                if !menus.isEmpty {
                    HStack(spacing: 8) {
                        ForEach(menus) { menu in TrackMenuButton(menu: menu) { model.selectTrack(menu.kind, $0) }.equatable() }
                    }
                }
                if let page = playback.page {
                    Toggle("Fill screen", isOn: Binding(get: { page.fill }, set: { model.setFill($0) }))
                        .font(.subheadline.weight(.medium)).padding(.horizontal, 14).frame(minHeight: Theme.tapTarget)
                        .background(Theme.surface, in: RoundedRectangle(cornerRadius: 16))
                        .accessibilityIdentifier("fill-screen")
                }
            }
        }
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
        }
    }
}
