import Foundation

public struct Hello: Codable, Equatable, Sendable {
    public var hub: HubRef
    public var session: String
    public var deviceId: String
    public var state: HubState
    /// Whether the hub sends Apple push for the lock-screen card (E10-S14); nil from a hub that predates it.
    public var push: PushInfo?
    enum CodingKeys: String, CodingKey { case t, hub, session, deviceId = "device_id", state, push }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        hub = try c.decode(HubRef.self, forKey: .hub)
        session = try c.decode(String.self, forKey: .session)
        deviceId = try c.decode(String.self, forKey: .deviceId)
        state = try c.decode(HubState.self, forKey: .state)
        push = try c.decodeIfPresent(PushInfo.self, forKey: .push)
    }

    public func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: CodingKeys.self)
        try c.encode("hello", forKey: .t)
        try c.encode(hub, forKey: .hub)
        try c.encode(session, forKey: .session)
        try c.encode(deviceId, forKey: .deviceId)
        try c.encode(state, forKey: .state)
        try c.encodeIfPresent(push, forKey: .push)
    }
}

public struct Toast: Codable, Equatable, Sendable {
    public var level: String
    public var message: String
}

public struct ActionFinished: Codable, Equatable, Sendable {
    public var runId: String
    public var id: String
    public var exitCode: Int
    public var durationMs: Int
    public var outputTail: String?
    enum CodingKeys: String, CodingKey { case runId = "run_id", id, exitCode = "exit_code", durationMs = "duration_ms", outputTail = "output_tail" }
}

/// Server push events. Unknown event names decode to `.unknown` so a newer hub never breaks an older app.
public enum HubEvent: Equatable, Sendable {
    case playback(PlaybackState)
    case volume(VolumeState)
    case foreground(Foreground)
    case tv(TvState)
    case mirroring(MirroringState)
    case bluetooth(BluetoothState)
    case audioSettings(AudioSettings)
    case appsChanged(version: Int)
    case actionsChanged(version: Int)
    case actionFinished(ActionFinished)
    case toast(Toast)
    case deviceRevoked(deviceId: String)
    case unknown(name: String, data: JSONValue)
}

public struct Ack: Codable, Equatable, Sendable {
    public var id: Int
    public var ok: Bool
    public var result: JSONValue?
    public var error: ApiErrorBody?
    enum CodingKeys: String, CodingKey { case t, id, ok, result, error }

    public init(id: Int, ok: Bool, result: JSONValue? = nil, error: ApiErrorBody? = nil) {
        self.id = id; self.ok = ok; self.result = result; self.error = error
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        id = try c.decode(Int.self, forKey: .id)
        ok = try c.decode(Bool.self, forKey: .ok)
        result = try c.decodeIfPresent(JSONValue.self, forKey: .result)
        error = try c.decodeIfPresent(ApiErrorBody.self, forKey: .error)
    }

    public func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: CodingKeys.self)
        try c.encode("ack", forKey: .t)
        try c.encode(id, forKey: .id)
        try c.encode(ok, forKey: .ok)
        try c.encodeIfPresent(result, forKey: .result)
        try c.encodeIfPresent(error, forKey: .error)
    }
}

public struct Pong: Codable, Equatable, Sendable {
    public var ts: Int64
    public var hubTs: Int64
    enum CodingKeys: String, CodingKey { case t, ts, hubTs = "hub_ts" }

    public init(ts: Int64, hubTs: Int64) { self.ts = ts; self.hubTs = hubTs }
    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        ts = try c.decode(Int64.self, forKey: .ts)
        hubTs = try c.decode(Int64.self, forKey: .hubTs)
    }
    public func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: CodingKeys.self)
        try c.encode("pong", forKey: .t)
        try c.encode(ts, forKey: .ts)
        try c.encode(hubTs, forKey: .hubTs)
    }
}

public enum ServerMessage: Equatable, Sendable {
    case hello(Hello)
    case event(HubEvent)
    case ack(Ack)
    case pong(Pong)
    case unknown(type: String)
}

extension ServerMessage: Decodable {
    private enum Keys: String, CodingKey { case t, evt, data }

    public init(from decoder: Decoder) throws {
        let k = try decoder.container(keyedBy: Keys.self)
        let type = try k.decode(String.self, forKey: .t)
        switch type {
        case "hello": self = .hello(try Hello(from: decoder))
        case "ack": self = .ack(try Ack(from: decoder))
        case "pong": self = .pong(try Pong(from: decoder))
        case "evt":
            let name = try k.decode(String.self, forKey: .evt)
            switch name {
            case "playback": self = .event(.playback(try k.decode(PlaybackState.self, forKey: .data)))
            case "volume": self = .event(.volume(try k.decode(VolumeState.self, forKey: .data)))
            case "foreground": self = .event(.foreground(try k.decode(Foreground.self, forKey: .data)))
            case "tv": self = .event(.tv(try k.decode(TvState.self, forKey: .data)))
            case "mirroring": self = .event(.mirroring(try k.decode(MirroringState.self, forKey: .data)))
            case "bluetooth": self = .event(.bluetooth(try k.decode(BluetoothState.self, forKey: .data)))
            case "audio_settings": self = .event(.audioSettings(try k.decode(AudioSettings.self, forKey: .data)))
            case "apps_changed": self = .event(.appsChanged(version: try k.decode(JSONValue.self, forKey: .data)["apps_version"]?.intValue ?? 0))
            case "actions_changed": self = .event(.actionsChanged(version: try k.decode(JSONValue.self, forKey: .data)["actions_version"]?.intValue ?? 0))
            case "action_finished": self = .event(.actionFinished(try k.decode(ActionFinished.self, forKey: .data)))
            case "toast": self = .event(.toast(try k.decode(Toast.self, forKey: .data)))
            case "device_revoked": self = .event(.deviceRevoked(deviceId: try k.decode(JSONValue.self, forKey: .data)["device_id"]?.stringValue ?? ""))
            default: self = .event(.unknown(name: name, data: (try? k.decode(JSONValue.self, forKey: .data)) ?? .null))
            }
        default: self = .unknown(type: type)
        }
    }
}

// MARK: - Client → hub

public enum MouseButton: String, Codable, Sendable { case left, right, middle }
public enum ButtonAction: String, Codable, Sendable { case down, up, click, double }

public enum ClientMessage: Equatable, Sendable {
    case ping(ts: Int64)
    case cmd(id: Int, name: String, args: JSONValue)
    case move(dx: Double, dy: Double)
    case scroll(dx: Double, dy: Double)
    case button(MouseButton, ButtonAction)
}

extension ClientMessage: Codable {
    private enum Keys: String, CodingKey { case t, ts, id, cmd, args, dx, dy, b, a }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: Keys.self)
        switch try c.decode(String.self, forKey: .t) {
        case "ping": self = .ping(ts: try c.decode(Int64.self, forKey: .ts))
        case "cmd": self = .cmd(id: try c.decode(Int.self, forKey: .id), name: try c.decode(String.self, forKey: .cmd), args: try c.decodeIfPresent(JSONValue.self, forKey: .args) ?? .object([:]))
        case "m": self = .move(dx: try c.decode(Double.self, forKey: .dx), dy: try c.decode(Double.self, forKey: .dy))
        case "s": self = .scroll(dx: try c.decode(Double.self, forKey: .dx), dy: try c.decode(Double.self, forKey: .dy))
        case "b": self = .button(try c.decode(MouseButton.self, forKey: .b), try c.decode(ButtonAction.self, forKey: .a))
        default: throw DecodingError.dataCorruptedError(forKey: .t, in: c, debugDescription: "unknown client message type")
        }
    }

    public func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: Keys.self)
        switch self {
        case .ping(let ts): try c.encode("ping", forKey: .t); try c.encode(ts, forKey: .ts)
        case .cmd(let id, let name, let args):
            try c.encode("cmd", forKey: .t); try c.encode(id, forKey: .id); try c.encode(name, forKey: .cmd); try c.encode(args, forKey: .args)
        case .move(let dx, let dy): try c.encode("m", forKey: .t); try c.encode(dx, forKey: .dx); try c.encode(dy, forKey: .dy)
        case .scroll(let dx, let dy): try c.encode("s", forKey: .t); try c.encode(dx, forKey: .dx); try c.encode(dy, forKey: .dy)
        case .button(let b, let a): try c.encode("b", forKey: .t); try c.encode(b, forKey: .b); try c.encode(a, forKey: .a)
        }
    }
}
