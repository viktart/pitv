import Foundation

enum GesturePhase { case undecided, scrubbing, vertical }

/// Pure rules of the touch surface (E10-S11). The Kotlin port (`:core` `TouchSurface.kt`) and the web port
/// (`web/app/core/touch.js`) use the same constants and test cases.
public enum TouchRules {
    public static let slop = 10.0 // points a finger may move and still be a tap
    public static let tapMaxSeconds = 0.25
    public static let swipeThreshold = 24.0 // outside the player: a drag shorter than this is OK
    public static let seekStep = 10.0
    public static let moveInterval = 1.0 / 30.0 // at most 30 scrub moves a second
    public static let cancelWindow = 1.0 // lifting this close to where the scrub began cancels it
    public static let tapAccumulateSeconds = 1.2

    /// The surface scrubs only while mpv is in front with a seekable video (not live, duration known).
    public static func scrubs(foregroundApp: String?, playback: PlaybackState?) -> Bool {
        guard foregroundApp == "mpv", let p = playback, !p.live, let d = p.duration, d > 0 else { return false }
        return p.status == "playing" || p.status == "paused"
    }

    public enum Zone: Equatable, Sendable { case left, middle, right }

    /// Left and right quarters are skip zones; the middle half is OK. Physical left stays "back" in right-to-left layouts, as on the Siri Remote.
    public static func zone(x: Double, width: Double) -> Zone {
        guard width > 0 else { return .middle }
        let f = x / width
        if f < 0.25 { return .left }
        if f >= 0.75 { return .right }
        return .middle
    }

    /// Seconds of video per point of finger travel. 1 s per 8 pt when slow (fine control near the target); from 800 pt/s up, 150 pt cross
    /// the whole video (so one fast swipe covers it), never less than 13x the slow rate. In between it blends.
    public static func gain(pointsPerSecond v: Double, duration: Double = 0) -> Double {
        let slow = 1.0 / 8.0
        let fast = max(duration / 150, slow * 13)
        let t = min(max((abs(v) - 100) / 700, 0), 1)
        return slow + t * (fast - slow)
    }

    public static func clampTarget(_ t: Double, duration: Double) -> Double { min(max(t, 0), max(0, duration - 1)) }

    public static func clockText(_ seconds: Double) -> String {
        let s = max(0, Int(seconds.rounded()))
        let (h, m, sec) = (s / 3600, (s % 3600) / 60, s % 60)
        return h > 0 ? String(format: "%d:%02d:%02d", h, m, sec) : String(format: "%d:%02d", m, sec)
    }

    public static func deltaText(_ delta: Double) -> String { (delta >= 0 ? "+" : "−") + clockText(abs(delta)) }

    /// The key a drag means outside the player: the dominant axis wins, short drags are OK.
    public static func swipeKey(dx: Double, dy: Double, threshold: Double = swipeThreshold) -> String {
        if abs(dx) < threshold && abs(dy) < threshold { return "ok" }
        return abs(dx) > abs(dy) ? (dx > 0 ? "right" : "left") : (dy > 0 ? "down" : "up")
    }

    public enum Action: Equatable, Sendable {
        case scrubBegin(position: Double)
        case scrubMove(position: Double, delta: Double)
        case scrubEnd(position: Double)
        case scrubCancel
        case seek(Double) // relative seconds, as the transport buttons send
        case key(String)
    }

    /// Classifies one touch, from finger down to lift. Feed it `update` for every movement and `end` on lift; it returns what to send.
    public struct Gesture: Sendable {
        let width: Double
        let startX: Double
        let scrubbing: Bool // fixed at touch-down: a drag that started in one mode finishes in it
        let startPosition: Double
        let duration: Double
        var phase: GesturePhase = .undecided
        var lastX = 0.0
        var lastT = 0.0
        var lastSent = -1.0
        public private(set) var target: Double
        public private(set) var tx = 0.0
        public private(set) var ty = 0.0

        public init(startX: Double, width: Double, scrubbing: Bool, position: Double = 0, duration: Double = 0) {
            self.width = width; self.startX = startX; self.scrubbing = scrubbing
            self.startPosition = position; self.duration = duration; self.target = position
        }

        public var isScrubbing: Bool { phase == .scrubbing }
        public var delta: Double { target - startPosition }

        /// `tx`, `ty`: finger travel since touch-down; `t`: seconds since touch-down.
        public mutating func update(tx: Double, ty: Double, t: Double) -> [Action] {
            self.tx = tx; self.ty = ty
            guard scrubbing else { return [] }
            var out: [Action] = []
            if phase == .undecided {
                if abs(tx) > slop && abs(tx) > abs(ty) {
                    phase = .scrubbing
                    out.append(.scrubBegin(position: startPosition))
                } else if abs(ty) > slop {
                    phase = .vertical
                }
                if phase != .scrubbing { return out }
            }
            guard phase == .scrubbing else { return out }
            let dt = max(t - lastT, 0.001)
            let dx = tx - lastX
            lastX = tx; lastT = t
            target = clampTarget(target + dx * gain(pointsPerSecond: dx / dt, duration: duration), duration: duration)
            if t - lastSent >= moveInterval {
                lastSent = t
                out.append(.scrubMove(position: target, delta: delta))
            }
            return out
        }

        public mutating func end(t: Double) -> [Action] {
            if !scrubbing { return [.key(swipeKey(dx: tx, dy: ty))] }
            switch phase {
            case .scrubbing:
                return abs(delta) <= cancelWindow ? [.scrubCancel] : [.scrubEnd(position: target)]
            case .vertical:
                return abs(ty) >= swipeThreshold ? [.key(ty > 0 ? "down" : "up")] : []
            case .undecided:
                guard t < tapMaxSeconds, abs(tx) <= slop, abs(ty) <= slop else { return [] }
                switch TouchRules.zone(x: startX, width: width) {
                case .left: return [.seek(-seekStep)]
                case .right: return [.seek(seekStep)]
                case .middle: return [.key("ok")]
                }
            }
        }
    }

    /// Edge taps in a row add up (three right taps = +30 s): the label to flash and the running total.
    public struct SkipAccumulator: Sendable {
        public private(set) var total = 0.0
        private var lastAt = -1e9
        public init() {}
        public mutating func add(_ seconds: Double, at now: Double) -> Double {
            if now - lastAt > tapAccumulateSeconds || (total != 0 && (total > 0) != (seconds > 0)) { total = 0 }
            total += seconds; lastAt = now
            return total
        }
        public static func label(_ total: Double) -> String { (total >= 0 ? "+" : "−") + String(Int(abs(total))) }
    }
}

/// How a held scroll button keeps scrolling: one full step on the press, then small ones often enough to look smooth.
public enum ScrollRepeat {
    public static let delayMs = 300
    public static let everyMs = 30
    /// The part of a press's step sent each time while held.
    public static let fraction = 0.25
    /// A release that never arrives must not scroll forever.
    public static let maxSeconds = 30
}
