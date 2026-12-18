import Foundation

/// Tells the hub which Apple push tokens this iPhone has (E10-S14), and only when they changed. The ActivityKit side hands it
/// hex tokens; what is sent and when lives here so it can be tested without ActivityKit.
public actor PushRegistrar {
    public typealias Send = @Sendable (_ cmd: String, _ args: JSONValue) async -> Bool

    private let send: Send
    private let environment: String
    private var startToken: String?
    private var cards: [String: String] = [:]
    public private(set) var active = false

    public init(environment: String, send: @escaping Send) {
        self.environment = environment; self.send = send
    }

    /// Push is in play only while the hub says it is on, the app was built with it, and the user did not switch it off.
    public func setActive(hubEnabled: Bool, builtWithPush: Bool, userOptIn: Bool) async {
        let now = hubEnabled && builtWithPush && userOptIn
        if now == active { return }
        active = now
        if now {
            if let t = startToken { _ = await register("start", t, nil) }
            for (id, t) in cards { _ = await register("update", t, id) }
        } else {
            await unregisterAll(keepLocal: true)
        }
    }

    /// The push-to-start token (once, and whenever it changes).
    public func startTokenChanged(_ hex: String) async {
        guard hex != startToken else { return }
        startToken = hex
        if active { _ = await register("start", hex, nil) }
    }

    /// A card's update token, when the card starts (or when iOS rotates it).
    public func cardTokenChanged(activityId: String, hex: String) async {
        guard cards[activityId] != hex else { return }
        cards[activityId] = hex
        if active { _ = await register("update", hex, activityId) }
    }

    public func cardEnded(activityId: String) async {
        guard cards.removeValue(forKey: activityId) != nil else { return }
        if active { _ = await send("push", .object(["op": "unregister", "kind": "update", "activity_id": .string(activityId)])) }
    }

    /// The hub forgot everything (a reconnect after a restart): say it all again.
    public func hubReconnected() async {
        guard active else { return }
        if let t = startToken { _ = await register("start", t, nil) }
        for (id, t) in cards { _ = await register("update", t, id) }
    }

    private func register(_ kind: String, _ token: String, _ activityId: String?) async -> Bool {
        var args: [String: JSONValue] = ["op": "register", "kind": .string(kind), "token": .string(token), "env": .string(environment)]
        if let activityId { args["activity_id"] = .string(activityId) }
        return await send("push", .object(args))
    }

    private func unregisterAll(keepLocal: Bool) async {
        if startToken != nil { _ = await send("push", .object(["op": "unregister", "kind": "start"])) }
        for id in cards.keys { _ = await send("push", .object(["op": "unregister", "kind": "update", "activity_id": .string(id)])) }
        if !keepLocal { startToken = nil; cards = [:] }
    }
}
