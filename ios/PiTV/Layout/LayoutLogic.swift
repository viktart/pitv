import Foundation
import PiTVKit

/// What the TV is showing, as far as the remote cares. The Adaptive layout builds its controls from this.
enum TVContext: String, CaseIterable, Identifiable, Sendable {
    case launcher, player, browse, app

    var id: String { rawValue }

    var title: String {
        switch self {
        case .launcher: "Launcher"
        case .player: "Player"
        case .browse: "Browser & desktop"
        case .app: "App"
        }
    }

    var icon: String {
        switch self {
        case .launcher: "square.grid.2x2"
        case .player: "play.fill"
        case .browse: "globe"
        case .app: "app"
        }
    }

    /// Browser names the hub reports as `foreground.app` (they come from `browser.browsers` in the hub config).
    private static let browserNames: Set<String> = ["brave", "chromium", "chrome", "firefox", "browser"]

    /// Hub `foreground.app` is `launcher`, `mpv`, `desktop`, `mirroring`, `unknown`, an apps.yaml id or a browser name.
    static func resolve(foreground: Foreground?, apps: [AppTile]) -> TVContext {
        guard let name = foreground?.app else { return .launcher }
        switch name {
        case "launcher", "mirroring": return .launcher
        case "mpv": return .player
        case "desktop", "unknown": return .browse
        default:
            if browserNames.contains(name.lowercased()) { return .browse }
            if let tile = apps.first(where: { $0.id == name }) { return tile.kind == "browser" ? .browse : .app }
            return .app
        }
    }

    /// A human name for the header: "Launcher", "Player", "YouTube", "Brave".
    static func title(for foreground: Foreground?, apps: [AppTile]) -> String {
        guard let name = foreground?.app else { return "Launcher" }
        switch name {
        case "launcher": return "Launcher"
        case "mpv": return "Player"
        case "desktop": return "Desktop"
        case "mirroring": return "Screen mirroring"
        case "unknown": return "Another window"
        default: return apps.first(where: { $0.id == name })?.title ?? name.capitalized
        }
    }

    /// What "Close" would close, or nil when there is nothing to close: the home screen, or a desktop with no window in front.
    static func closableTitle(foreground: Foreground?, apps: [AppTile]) -> String? {
        guard let foreground, !foreground.appId.isEmpty, foreground.app != "launcher" else { return nil }
        return title(for: foreground, apps: apps)
    }
}

/// What fills the middle of the Adaptive center layout, and what its switch button offers instead.
enum MainSurface: String, Sendable {
    case player, dpad, trackpad

    struct Pair: Equatable, Sendable { let main: MainSurface, other: MainSurface }

    var title: String {
        switch self {
        case .player: "Player"
        case .dpad: "D-pad"
        case .trackpad: "Trackpad"
        }
    }

    var icon: String {
        switch self {
        case .player: "play.rectangle"
        case .dpad: "dpad"
        case .trackpad: "rectangle.and.hand.point.up.left"
        }
    }

    static func pair(for context: TVContext, hasMedia: Bool) -> Pair {
        switch context {
        case .player where hasMedia: Pair(main: .player, other: .dpad)
        case .browse: Pair(main: .trackpad, other: .dpad)
        case .player, .launcher, .app: Pair(main: .dpad, other: .trackpad)
        }
    }
}

/// Which quick actions are shown where.
enum QuickActionList {
    /// Actions the hub ships that the TV tiles and the power section already cover.
    private static let hiddenIDs: Set<String> = ["sys.restart-hub", "sys.reboot", "sys.shutdown", "sys.airplay-toggle"]

    static func visible(_ actions: [QuickAction]) -> [QuickAction] { actions.filter { !hiddenIDs.contains($0.id) } }

    /// The ones safe to start with a single tap in passing: those that ask first are left out.
    static func shortcuts(_ actions: [QuickAction]) -> [QuickAction] { visible(actions).filter { !$0.confirm } }
}

/// Live typing: turns a change in a text field into what has to happen on the TV (Backspaces, then new text).
enum LiveTyping {
    struct Edit: Equatable {
        var backspaces: Int
        var text: String
        var isEmpty: Bool { backspaces == 0 && text.isEmpty }
    }

    /// Characters (grapheme clusters) match what Backspace removes on the Pi.
    static func edit(from old: String, to new: String) -> Edit {
        let o = Array(old), n = Array(new)
        var common = 0
        while common < o.count, common < n.count, o[common] == n[common] { common += 1 }
        return Edit(backspaces: o.count - common, text: String(n[common...]))
    }

    /// The hub accepts at most 4096 bytes per `text` command; stay well under it.
    static func chunks(_ text: String, size: Int = 500) -> [String] {
        var out: [String] = [], current = ""
        for ch in text {
            current.append(ch)
            if current.count >= size { out.append(current); current = "" }
        }
        if !current.isEmpty { out.append(current) }
        return out
    }
}

/// Trackpad maths, kept out of the gesture code so it can be tested.
enum TrackpadMath {
    /// Pointer delta after the speed-dependent gain (slow = precise, fast = far).
    static func pointerDelta(dx: Double, dy: Double, sensitivity: Double) -> (dx: Double, dy: Double) {
        let speed = hypot(dx, dy)
        let gain = sensitivity * (1 + min(speed / 20, 2))
        return (dx * gain, dy * gain)
    }

    /// Wheel notches for a two-finger drag of `translation` points. Natural scrolling: the page follows the fingers.
    /// The hub's convention: positive dy = content moves up.
    static func scrollNotches(translation: Double, natural: Bool, speed: Double, pointsPerNotch: Double = 24) -> Double {
        let notches = translation / pointsPerNotch * speed
        return natural ? -notches : notches
    }
}
