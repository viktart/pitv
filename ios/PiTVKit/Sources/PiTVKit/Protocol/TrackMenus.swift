import Foundation

/// Which menus Now Playing shows for what is playing (E13-S11). Pure, so both players (mpv and a page video) and the tests share it.
public struct TrackMenu: Equatable, Sendable, Identifiable {
    public enum Kind: String, Sendable { case subtitles, audio, quality }

    public struct Entry: Equatable, Sendable {
        /// `nil` is "Off" (subtitles only).
        public var id: String?
        public var label: String
        public var selected: Bool
    }

    public var kind: Kind
    public var entries: [Entry]
    public var id: Kind { kind }

    public var title: String {
        switch kind {
        case .subtitles: "Subtitles"
        case .audio: "Audio"
        case .quality: "Quality"
        }
    }
}

public enum TrackMenus {
    /// Subtitles needs one track or more and gets "Off"; Audio and Quality need a choice, so two or more.
    public static func make(_ playback: PlaybackState?) -> [TrackMenu] {
        guard let tracks = playback?.tracks else { return [] }
        var menus: [TrackMenu] = []
        if let list = tracks.subtitles, !list.isEmpty {
            let off = TrackMenu.Entry(id: nil, label: "Off", selected: !list.contains(where: \.selected))
            menus.append(TrackMenu(kind: .subtitles, entries: [off] + list.map(entry)))
        }
        if let list = tracks.audio, list.count >= 2 { menus.append(TrackMenu(kind: .audio, entries: list.map(entry))) }
        if let list = tracks.quality, list.count >= 2 { menus.append(TrackMenu(kind: .quality, entries: list.map(entry))) }
        return menus
    }

    private static func entry(_ track: Track) -> TrackMenu.Entry {
        TrackMenu.Entry(id: track.id, label: track.label, selected: track.selected)
    }
}
