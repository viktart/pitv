import Foundation

// MARK: - HTTP

/// Whether the hub sends Apple push for the iPhone lock-screen card (E10-S14). Off unless the owner turned it on.
public struct PushInfo: Codable, Equatable, Sendable { public var enabled: Bool }

public struct HubInfo: Codable, Equatable, Sendable {
    public var id: String
    public var name: String
    public var api: Int
    public var version: String
    public var minClientApi: Int
    public var tls: Bool
    public var tlsFingerprint: String?
    public var push: PushInfo?

    public init(id: String, name: String, api: Int, version: String, minClientApi: Int, tls: Bool, tlsFingerprint: String? = nil, push: PushInfo? = nil) {
        self.id = id; self.name = name; self.api = api; self.version = version; self.minClientApi = minClientApi; self.tls = tls; self.tlsFingerprint = tlsFingerprint
        self.push = push
    }

    enum CodingKeys: String, CodingKey { case id, name, api, version, minClientApi = "min_client_api", tls, tlsFingerprint = "tls_fingerprint", push }
}

public struct HubRef: Codable, Equatable, Sendable {
    public var id: String
    public var name: String
    public var api: Int
    public var version: String?
}

public struct PairStartRequest: Codable, Equatable, Sendable {
    public var deviceName: String
    public var platform: String
    public var clientApi: Int?

    public init(deviceName: String, platform: String, clientApi: Int? = 1) {
        self.deviceName = deviceName; self.platform = platform; self.clientApi = clientApi
    }
    enum CodingKeys: String, CodingKey { case deviceName = "device_name", platform, clientApi = "client_api" }
}

public struct PairStartResponse: Codable, Equatable, Sendable {
    public var pairingId: String
    public var expiresIn: Int
    public var codeLength: Int
    enum CodingKeys: String, CodingKey { case pairingId = "pairing_id", expiresIn = "expires_in", codeLength = "code_length" }
}

public struct PairConfirmRequest: Codable, Equatable, Sendable {
    public var pairingId: String
    public var code: String
    /// Browsers ask for `"cookie"` (the hub keeps the token in an HttpOnly cookie). The native apps leave it nil.
    public var session: String?
    public init(pairingId: String, code: String, session: String? = nil) {
        self.pairingId = pairingId; self.code = code; self.session = session
    }
    enum CodingKeys: String, CodingKey { case pairingId = "pairing_id", code, session }
}

public enum PairingError: Error, Equatable, Sendable {
    /// The hub answered a native pairing without a token (it handed out a cookie session instead).
    case missingToken
}

public struct PairConfirmResponse: Codable, Equatable, Sendable {
    public var deviceId: String
    /// Absent when the hub put the token in a session cookie (web clients). A native app needs it: see ``requireToken()``.
    public var token: String?
    public var hub: HubRef
    enum CodingKeys: String, CodingKey { case deviceId = "device_id", token, hub }

    /// The token a native app must store; a missing or empty one is an error.
    public func requireToken() throws -> String {
        guard let token, !token.isEmpty else { throw PairingError.missingToken }
        return token
    }
}

/// `app` opens the link in an app on the Pi, e.g. the YouTube app (ADR-022). Ask `HubHTTP.playOptions` before offering it: older hubs refuse it.
public enum PlayMode: String, Codable, Sendable { case auto, now, queue, browser, app }

public struct PlayRequest: Codable, Equatable, Sendable {
    public var url: String
    public var mode: PlayMode?
    public var sponsorblock: Bool?
    public var start: Double?
    public var source: String?
    /// With `mode: .app`: an `apps.yaml` id. nil = the first installed app that opens the link.
    public var app: String?

    public init(url: String, mode: PlayMode? = nil, sponsorblock: Bool? = nil, start: Double? = nil, source: String? = nil, app: String? = nil) {
        self.url = url; self.mode = mode; self.sponsorblock = sponsorblock; self.start = start; self.source = source; self.app = app
    }
}

public struct PlayResponse: Codable, Equatable, Sendable {
    public var result: String
    public var itemId: String?
    public var normalizedUrl: String?
    /// The `apps.yaml` id that opened the link, with `result == "opened_in_app"`.
    public var app: String?
    enum CodingKeys: String, CodingKey { case result, itemId = "item_id", normalizedUrl = "normalized_url", app }
}

/// One choice from `GET /api/v1/play/options`. `mode` stays a string: a newer hub may name a mode this app does not know.
public struct PlayOption: Codable, Equatable, Sendable {
    public var mode: String
    public var app: String?
    public var title: String?
    public init(mode: String, app: String? = nil, title: String? = nil) { self.mode = mode; self.app = app; self.title = title }
}

public struct PlayOptions: Codable, Equatable, Sendable {
    public var normalizedUrl: String
    public var kind: String
    public var options: [PlayOption]
    enum CodingKeys: String, CodingKey { case normalizedUrl = "normalized_url", kind, options }
    public init(normalizedUrl: String, kind: String, options: [PlayOption]) { self.normalizedUrl = normalizedUrl; self.kind = kind; self.options = options }
}

public struct AppTile: Codable, Equatable, Sendable, Identifiable {
    public var id: String
    public var title: String
    public var icon: String
    public var kind: String
    public var running: Bool
}

public struct AppsResponse: Codable, Equatable, Sendable { public var apps: [AppTile] }

public struct QuickAction: Codable, Equatable, Sendable, Identifiable {
    public var id: String
    public var title: String
    public var icon: String
    public var confirm: Bool
    public var output: String
    public var group: String?
}

public struct ActionsResponse: Codable, Equatable, Sendable { public var actions: [QuickAction] }

public struct PairedDevice: Codable, Equatable, Sendable, Identifiable {
    public var id: String
    public var name: String
    public var platform: String
    public var pairedAt: Int64
    public var lastSeen: Int64?
    public var isSelf: Bool
    enum CodingKeys: String, CodingKey { case id, name, platform, pairedAt = "paired_at", lastSeen = "last_seen", isSelf = "is_self" }
}

public struct BluetoothDevice: Codable, Equatable, Sendable, Identifiable {
    public var address: String
    public var name: String
    public var audio: Bool
    public var paired: Bool
    public var connected: Bool
    public var trusted: Bool
    public var id: String { address }
}

public struct BluetoothState: Codable, Equatable, Sendable {
    public var available: Bool
    public var scanning: Bool
    public var pairing: String?
    public var devices: [BluetoothDevice]
}

/// What phones can tune about the sound (E16-S03). Per-output values are keyed by the output's name.
public struct AudioSettings: Codable, Equatable, Sendable {
    public var startVolume: Int?
    public var maxVolume: Int
    public var delayMs: [String: Int]
    public var volumes: [String: Int]
    enum CodingKeys: String, CodingKey { case startVolume = "start_volume", maxVolume = "max_volume", delayMs = "delay_ms", volumes }
}

public struct DevicesResponse: Codable, Equatable, Sendable { public var devices: [PairedDevice] }

public struct SystemStatus: Codable, Equatable, Sendable {
    public struct Wifi: Codable, Equatable, Sendable {
        public var ssid: String?
        public var signalDbm: Int?
        enum CodingKeys: String, CodingKey { case ssid, signalDbm = "signal_dbm" }
    }
    public struct Mem: Codable, Equatable, Sendable {
        public var totalMb: Int
        public var usedMb: Int
        enum CodingKeys: String, CodingKey { case totalMb = "total_mb", usedMb = "used_mb" }
    }
    public struct Disk: Codable, Equatable, Sendable {
        public var freeGb: Double
        enum CodingKeys: String, CodingKey { case freeGb = "free_gb" }
    }
    public struct Versions: Codable, Equatable, Sendable {
        public var mpv: String?
        public var ytDlp: String?
        public var deno: String?
        enum CodingKeys: String, CodingKey { case mpv, ytDlp = "yt_dlp", deno }
    }
    public struct Display: Codable, Equatable, Sendable { public var mode: String? }

    public var hubVersion: String
    public var uptimeS: Int
    public var ips: [String]
    public var wifi: Wifi?
    public var cpuTempC: Double?
    public var load: [Double]
    public var mem: Mem?
    public var disk: Disk?
    public var throttled: String?
    public var versions: Versions?
    public var display: Display?

    enum CodingKeys: String, CodingKey {
        case hubVersion = "hub_version", uptimeS = "uptime_s", ips, wifi, cpuTempC = "cpu_temp_c", load, mem, disk, throttled, versions, display
    }
}

public struct ApiErrorBody: Codable, Equatable, Sendable, Error {
    public var code: String
    public var message: String
    public var details: JSONValue?
}

public struct ApiErrorEnvelope: Codable, Equatable, Sendable { public var error: ApiErrorBody }

// MARK: - State (hello snapshot and events)

public struct Foreground: Codable, Equatable, Sendable {
    public var app: String
    public var appId: String
    enum CodingKeys: String, CodingKey { case app, appId = "app_id" }
}

public struct PlaybackItem: Codable, Equatable, Sendable, Identifiable {
    public var id: String
    public var url: String
    public var title: String?
    public var thumbnail: String?
    public var source: String?
}

public struct PlaybackError: Codable, Equatable, Sendable {
    public var code: String
    public var message: String
}

/// One entry of a Subtitles, Audio or Quality menu (E13-S11, ADR-023). `id` is opaque: it goes back in `select_track`.
public struct Track: Codable, Equatable, Sendable, Identifiable {
    public var id: String
    public var label: String
    public var lang: String?
    public var selected: Bool
    public init(id: String, label: String, lang: String? = nil, selected: Bool = false) {
        self.id = id; self.label = label; self.lang = lang; self.selected = selected
    }
}

/// `nil` for a kind: the player cannot tell or cannot switch it, and the menu is hidden.
public struct Tracks: Codable, Equatable, Sendable {
    public var subtitles: [Track]?
    public var audio: [Track]?
    public var quality: [Track]?
    /// The menus of a series in a web page.
    public var season: [Track]?
    public var episode: [Track]?
    public init(subtitles: [Track]? = nil, audio: [Track]? = nil, quality: [Track]? = nil, season: [Track]? = nil, episode: [Track]? = nil) {
        self.subtitles = subtitles; self.audio = audio; self.quality = quality; self.season = season; self.episode = episode
    }
}

/// How subtitles look and when they show (E13-S11). Absent when the video has no subtitles.
public struct SubtitleStyle: Codable, Equatable, Sendable {
    public var size: Int
    public var lift: Int
    /// "default" (the player's own), "on" or "off".
    public var background: String
    public var yellow: Bool
    public var delay: Double
    public init(size: Int = 100, lift: Int = 0, background: String = "default", yellow: Bool = false, delay: Double = 0) {
        self.size = size; self.lift = lift; self.background = background; self.yellow = yellow; self.delay = delay
    }

    /// The next value of a step button, inside what the hub accepts.
    public func stepped(size steps: Int) -> Int { min(250, max(50, size + 25 * steps)) }
    public func stepped(lift steps: Int) -> Int { min(10, max(0, lift + steps)) }
    public func stepped(delay steps: Int) -> Double { min(60, max(-60, ((delay + 0.5 * Double(steps)) * 10).rounded() / 10)) }
    public var delayText: String { delay == 0 ? "0 s" : String(format: "%+.1f s", delay) }
}

/// Where a page video lives (`player == "page"` only).
public struct PageInfo: Codable, Equatable, Sendable {
    public var origin: String
    public var topHost: String
    public var fill: Bool
    public var adapter: String?
    enum CodingKeys: String, CodingKey { case origin, topHost = "top_host", fill, adapter }
}

/// The video of an app such as the YouTube TV app (`player == "app"` only; E13-S12, ADR-024).
public struct AppPlayerInfo: Codable, Equatable, Sendable {
    /// An apps.yaml id.
    public var app: String
    /// The channel.
    public var artist: String?
    /// The controls that work ("seek", "next", "previous", "subtitles", "speed_step"); names not known are ignored.
    public var controls: [String]
    public init(app: String, artist: String? = nil, controls: [String] = []) { self.app = app; self.artist = artist; self.controls = controls }
    public func offers(_ control: String) -> Bool { controls.contains(control) }
}

public struct PlaybackState: Codable, Equatable, Sendable {
    public var status: String
    public var item: PlaybackItem?
    public var position: Double?
    public var duration: Double?
    public var paused: Bool
    public var speed: Double
    public var live: Bool
    public var queue: [PlaybackItem]
    public var error: PlaybackError?
    public var resumeFrom: Double?
    /// "mpv", "page" (a video in a web page, controlled through the browser extension) or "app" (the video of the YouTube app in
    /// front); absent from an older hub means mpv.
    public var player: String?
    public var tracks: Tracks?
    public var page: PageInfo?
    public var subtitleStyle: SubtitleStyle?
    public var appPlayer: AppPlayerInfo?
    public var isPage: Bool { player == "page" }
    public var isApp: Bool { player == "app" }
    enum CodingKeys: String, CodingKey {
        case status, item, position, duration, paused, speed, live, queue, error, resumeFrom = "resume_from", player, tracks, page
        case subtitleStyle = "subtitle_style", appPlayer = "app_player"
    }
}

public struct SinkRef: Codable, Equatable, Sendable {
    public var id: String
    public var name: String
}

public struct VolumeState: Codable, Equatable, Sendable {
    public var level: Int
    public var muted: Bool
    public var sink: SinkRef?
}

public struct TvIrSet: Codable, Equatable, Sendable {
    public var setId: String?
    public var tableVersion: Int?
    public var pronto: [String: String]?
    enum CodingKeys: String, CodingKey { case setId = "set_id", tableVersion = "table_version", pronto }
}

public struct TvState: Codable, Equatable, Sendable {
    public var power: String
    public var activeSource: Bool
    public var cecAvailable: Bool
    public var brand: String?
    public var model: String?
    public var ir: TvIrSet?
    enum CodingKeys: String, CodingKey { case power, activeSource = "active_source", cecAvailable = "cec_available", brand, model, ir }
}

public struct MirroringState: Codable, Equatable, Sendable {
    public struct Airplay: Codable, Equatable, Sendable {
        public var enabled: Bool
        public var active: Bool
        public var client: String?
    }
    public struct Android: Codable, Equatable, Sendable {
        public var active: Bool
        public var device: String?
    }
    public var airplay: Airplay
    public var android: Android
}

public struct HubState: Codable, Equatable, Sendable {
    public var foreground: Foreground
    public var playback: PlaybackState
    public var volume: VolumeState
    public var tv: TvState
    public var mirroring: MirroringState
    public var appsVersion: Int
    public var actionsVersion: Int
    enum CodingKeys: String, CodingKey { case foreground, playback, volume, tv, mirroring, appsVersion = "apps_version", actionsVersion = "actions_version" }
}
