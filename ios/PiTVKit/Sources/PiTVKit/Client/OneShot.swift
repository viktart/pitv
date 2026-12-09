import Foundation

public enum OneShotError: Error, Equatable, Sendable {
    /// No token for this hub: the phone has to be paired in the app first.
    case notPaired
    /// The hub revoked this phone.
    case revoked
    /// The hub did not answer in time (TV unplugged, other Wi-Fi, ...).
    case unreachable
    /// The hub answered with an error.
    case hub(String)

    public var message: String {
        switch self {
        case .notPaired: "Pair this phone with your Pi TV in the app first."
        case .revoked: "This phone was removed from the hub. Pair it again in the app."
        case .unreachable: "Can't reach the TV. Is it on the same Wi-Fi?"
        case .hub(let m): m
        }
    }
}

/// Sends a single command over a short-lived connection. Used by Siri Shortcuts and anything else that runs without
/// the app's long-lived `HubClient`: connect, wait for `hello`, send, ack, close.
public struct OneShot: Sendable {
    public var tokens: TokenStore
    public var transport: @Sendable (HubRecord) -> HubTransport
    public var timeout: Duration

    public init(
        tokens: TokenStore,
        transport: @escaping @Sendable (HubRecord) -> HubTransport = { URLSessionTransport(pinnedFingerprint: $0.tlsFingerprint) },
        timeout: Duration = .seconds(6)
    ) {
        self.tokens = tokens; self.transport = transport; self.timeout = timeout
    }

    @discardableResult
    public func send(_ cmd: String, _ args: JSONValue = .object([:]), to hub: HubRecord) async throws -> Ack {
        guard let token = tokens.token(hubId: hub.id) else { throw OneShotError.notPaired }
        let client = HubClient(url: hub.wsURL, token: token, transport: transport(hub))
        await client.start()
        defer { Task { await client.stop() } }
        guard try await waitConnected(client) else { throw OneShotError.unreachable }
        do {
            return try await client.send(cmd, args)
        } catch HubClientError.hub(let e) {
            throw e.code == "unauthorized" ? OneShotError.revoked : OneShotError.hub(e.message)
        } catch {
            throw OneShotError.unreachable
        }
    }

    /// True once connected within the timeout. Throws `.revoked` if the hub refuses this phone.
    private func waitConnected(_ client: HubClient) async throws -> Bool {
        let limit = timeout
        let result: ConnectionState? = await withTaskGroup(of: ConnectionState?.self) { group in
            group.addTask {
                for await s in await client.states() where s == .connected || s == .revoked { return s }
                return nil
            }
            group.addTask {
                try? await Task.sleep(for: limit)
                return nil
            }
            let first = await group.next() ?? nil
            group.cancelAll()
            return first
        }
        if result == .revoked { throw OneShotError.revoked }
        return result == .connected
    }
}
