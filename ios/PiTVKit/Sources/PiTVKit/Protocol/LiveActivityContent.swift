import Foundation

/// What the lock-screen card (a Live Activity, E10-S13) shows, worked out from the hub's playback state. Pure, so the same
/// cases (`protocol/now-playing-cases.json`) are tested here and on Android.
public struct LiveActivityContent: Codable, Hashable, Sendable {
    /// Without push the card cannot learn about a pause or stop made elsewhere, so it calls itself stale after this long.
    public static let staleSeconds: TimeInterval = 300
    /// A card is kept this long after the video should have ended, in case the hub's "idle" never reaches the phone.
    public static let endGraceSeconds: TimeInterval = 30

    public var title: String
    /// The site the video comes from ("YouTube", "example.org"), not who sent it.
    public var source: String
    public var live: Bool
    public var paused: Bool
    public var speed: Double
    /// Seconds into the video when the hub reported it (`asOf`); nil for live streams.
    public var elapsed: Double?
    public var duration: Double?
    public var asOf: Date

    // The same JSON travels in an Apple push, whose content-state the system decodes with a plain decoder: keys are snake_case and
    // the date is Unix seconds, so nothing depends on a date strategy.
    enum CodingKeys: String, CodingKey { case title, source, live, paused, speed, elapsed, duration, asOf = "as_of" }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        title = try c.decode(String.self, forKey: .title)
        source = try c.decode(String.self, forKey: .source)
        live = try c.decode(Bool.self, forKey: .live)
        paused = try c.decode(Bool.self, forKey: .paused)
        speed = try c.decode(Double.self, forKey: .speed)
        elapsed = try c.decodeIfPresent(Double.self, forKey: .elapsed)
        duration = try c.decodeIfPresent(Double.self, forKey: .duration)
        asOf = Date(timeIntervalSince1970: try c.decode(Double.self, forKey: .asOf))
    }

    public func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: CodingKeys.self)
        try c.encode(title, forKey: .title); try c.encode(source, forKey: .source)
        try c.encode(live, forKey: .live); try c.encode(paused, forKey: .paused); try c.encode(speed, forKey: .speed)
        try c.encodeIfPresent(elapsed, forKey: .elapsed); try c.encodeIfPresent(duration, forKey: .duration)
        try c.encode(asOf.timeIntervalSince1970, forKey: .asOf)
    }

    public init(title: String, source: String, live: Bool, paused: Bool, speed: Double, elapsed: Double?, duration: Double?, asOf: Date) {
        self.title = title; self.source = source; self.live = live; self.paused = paused
        self.speed = speed; self.elapsed = elapsed; self.duration = duration; self.asOf = asOf
    }

    /// nil when nothing is loaded (idle or error): there is no card to show.
    public static func make(_ pb: PlaybackState, asOf: Date) -> LiveActivityContent? {
        guard pb.status == "playing" || pb.status == "paused" || pb.status == "loading" else { return nil }
        let url = pb.item?.url ?? ""
        let title = pb.item?.title?.trimmingCharacters(in: .whitespaces).nonEmpty ?? (url.nonEmpty ?? "Pi TV")
        return LiveActivityContent(
            title: title, source: pb.appPlayer.map { appName($0.app) } ?? siteName(url), live: pb.live, paused: pb.paused || pb.status == "paused", speed: pb.speed,
            elapsed: pb.live ? nil : max(pb.position ?? 0, 0), duration: pb.live ? nil : pb.duration.flatMap { $0 > 0 ? $0 : nil }, asOf: asOf
        )
    }

    /// The name of the app whose video plays (it has no address to take a site name from).
    public static func appName(_ id: String) -> String { id == "youtube" ? "YouTube" : id.capitalized }

    public static func siteName(_ url: String) -> String {
        guard let host = URL(string: url)?.host?.lowercased() else { return "Pi TV" }
        let bare = host.hasPrefix("www.") ? String(host.dropFirst(4)) : host
        switch bare {
        case "youtube.com", "youtu.be", "m.youtube.com", "music.youtube.com": return "YouTube"
        case "vimeo.com", "player.vimeo.com": return "Vimeo"
        case "twitch.tv": return "Twitch"
        default: return bare
        }
    }

    /// `m:ss` or `h:mm:ss`.
    public static func clock(_ seconds: Double) -> String { TouchRules.clockText(seconds) }

    public var isPlaying: Bool { !paused }

    /// Seconds of real time the rest of the video takes at the current speed.
    public var remainingRealSeconds: Double? {
        guard let elapsed, let duration, speed > 0 else { return nil }
        return max(duration - elapsed, 0) / speed
    }

    /// The range for `ProgressView(timerInterval:)` while playing: it fills at one second per second, so at another speed the
    /// interval is the video's length divided by the speed, placed so that `asOf` falls at the right point.
    public var timerRange: ClosedRange<Date>? {
        guard let elapsed, let duration, speed > 0, duration > 0 else { return nil }
        let start = asOf.addingTimeInterval(-elapsed / speed)
        return start...start.addingTimeInterval(duration / speed)
    }

    /// Progress to show while paused (a fixed value, 0...1).
    public var pausedProgress: Double? {
        guard let elapsed, let duration, duration > 0 else { return nil }
        return min(max(elapsed / duration, 0), 1)
    }

    /// When the video should be over; at any speed other than 1 the card shows this time instead of a counting timer.
    public var predictedEnd: Date? { isPlaying ? remainingRealSeconds.map { asOf.addingTimeInterval($0) } : nil }

    public var showsEndTime: Bool { abs(speed - 1) > 0.01 && predictedEnd != nil }

    /// The earlier of the predicted end plus a short grace, and a fixed time after the last confirmed state.
    public var staleDate: Date {
        let cap = asOf.addingTimeInterval(Self.staleSeconds)
        guard let end = predictedEnd else { return cap }
        return min(cap, end.addingTimeInterval(Self.endGraceSeconds))
    }

    public func isStale(at now: Date) -> Bool { now >= staleDate }

    /// Whether `self` (new) is different enough from what the card already shows to be worth one of the few updates a Live
    /// Activity gets: anything but the position ticking along, or a jump of more than two seconds from where it should be.
    public func needsUpdate(over old: LiveActivityContent) -> Bool {
        if title != old.title || source != old.source || live != old.live || paused != old.paused || speed != old.speed || duration != old.duration {
            return true
        }
        guard let elapsed, let oldElapsed = old.elapsed else { return false }
        let predicted = oldElapsed + (old.paused ? 0 : asOf.timeIntervalSince(old.asOf) * old.speed)
        return abs(elapsed - predicted) > 2
    }

    public func refreshed(from pb: PlaybackState, asOf: Date) -> LiveActivityContent? { Self.make(pb, asOf: asOf) }
}

private extension String {
    var nonEmpty: String? { isEmpty ? nil : self }
}
