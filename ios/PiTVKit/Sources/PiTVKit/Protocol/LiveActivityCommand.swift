import Foundation

/// One of the five buttons on the lock-screen card (E10-S13).
public enum LiveActivityCommand: String, Codable, Sendable, CaseIterable {
    case back, playPause, forward, volumeDown, volumeUp

    public var wire: (cmd: String, args: JSONValue) {
        switch self {
        case .back: ("playback", .object(["op": "seek", "value": -10]))
        case .forward: ("playback", .object(["op": "seek", "value": 10]))
        case .playPause: ("playback", .object(["op": "toggle"]))
        case .volumeDown: ("volume", .object(["op": "step", "value": -5]))
        case .volumeUp: ("volume", .object(["op": "step", "value": 5]))
        }
    }
}

/// What a button press does to the card.
public enum LiveActivityUpdate: Equatable, Sendable {
    case content(LiveActivityContent)
    /// Nothing is playing any more: the card goes.
    case ended
    /// The hub could not be reached or refused: the card keeps its content and says so.
    case failed(String)
}

public enum LiveActivityRunner {
    public static let unreachable = "Can't reach Pi TV"

    /// Sends the command, then reads the hub's state and works out what the card should show. A failure never throws: it is an
    /// update that says so, so a button on a lock screen can't crash anything.
    public static func run(
        _ command: LiveActivityCommand,
        send: @Sendable (String, JSONValue) async throws -> Void,
        readState: @Sendable () async throws -> HubState,
        now: @Sendable () -> Date = { Date() }
    ) async -> LiveActivityUpdate {
        do {
            let w = command.wire
            try await send(w.cmd, w.args)
        } catch let e as OneShotError {
            switch e {
            case .hub(let m): return .failed(m)
            default: return .failed(unreachable)
            }
        } catch { return .failed(unreachable) }
        do {
            let state = try await readState()
            guard let content = LiveActivityContent.make(state.playback, asOf: now()) else { return .ended }
            return .content(content)
        } catch {
            return .failed(unreachable)
        }
    }
}
