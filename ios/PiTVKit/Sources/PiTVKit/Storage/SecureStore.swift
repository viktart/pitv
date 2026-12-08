import Foundation
import Security

/// A paired hub (non-secret; the token lives in the Keychain).
public struct HubRecord: Codable, Equatable, Sendable, Identifiable {
    public var id: String
    public var name: String
    public var host: String
    public var port: Int
    /// SHA-256 fingerprint of the hub's pinned certificate; nil means plain http/ws (the default).
    public var tlsFingerprint: String?
    public init(id: String, name: String, host: String, port: Int = 8765, tlsFingerprint: String? = nil) {
        self.id = id; self.name = name; self.host = host; self.port = port; self.tlsFingerprint = tlsFingerprint
    }

    public var httpBase: URL { URL(string: "\(tlsFingerprint == nil ? "http" : "https")://\(host):\(port)")! }
    public var wsURL: URL { URL(string: "\(tlsFingerprint == nil ? "ws" : "wss")://\(host):\(port)/api/v1/ws")! }
}

public protocol TokenStore: Sendable {
    func saveToken(_ token: String, hubId: String) throws
    func token(hubId: String) -> String?
    func deleteToken(hubId: String)
}

public enum StoreError: Error, Equatable { case keychain(OSStatus) }

/// Tokens in the Keychain, `kSecAttrAccessibleAfterFirstUnlock`, optionally in a shared access group (app + share extension).
public struct KeychainTokenStore: TokenStore {
    public let service: String
    public let accessGroup: String?

    public init(service: String = "tv.pi.hub-token", accessGroup: String? = nil) { self.service = service; self.accessGroup = accessGroup }

    private func query(_ hubId: String) -> [String: Any] {
        var q: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service, kSecAttrAccount as String: hubId]
        if let accessGroup { q[kSecAttrAccessGroup as String] = accessGroup }
        return q
    }

    public func saveToken(_ token: String, hubId: String) throws {
        deleteToken(hubId: hubId)
        var q = query(hubId)
        q[kSecValueData as String] = Data(token.utf8)
        q[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlock
        let status = SecItemAdd(q as CFDictionary, nil)
        guard status == errSecSuccess else { throw StoreError.keychain(status) }
    }

    public func token(hubId: String) -> String? {
        var q = query(hubId)
        q[kSecReturnData as String] = true
        q[kSecMatchLimit as String] = kSecMatchLimitOne
        var out: CFTypeRef?
        guard SecItemCopyMatching(q as CFDictionary, &out) == errSecSuccess, let data = out as? Data else { return nil }
        return String(data: data, encoding: .utf8)
    }

    public func deleteToken(hubId: String) { SecItemDelete(query(hubId) as CFDictionary) }
}

public final class InMemoryTokenStore: TokenStore, @unchecked Sendable {
    private let lock = NSLock()
    private var tokens: [String: String] = [:]
    public init() {}
    public func saveToken(_ token: String, hubId: String) throws { lock.withLock { tokens[hubId] = token } }
    public func token(hubId: String) -> String? { lock.withLock { tokens[hubId] } }
    public func deleteToken(hubId: String) { lock.withLock { tokens[hubId] = nil } }
}

/// Non-secret preferences (hub list, last hub, default share mode) in an App Group `UserDefaults`.
public struct PrefsStore: @unchecked Sendable {
    private let defaults: UserDefaults
    public init(suite: String? = nil) { defaults = suite.flatMap(UserDefaults.init(suiteName:)) ?? .standard }

    public var hubs: [HubRecord] {
        get { (defaults.data(forKey: "hubs")).flatMap { try? JSONDecoder().decode([HubRecord].self, from: $0) } ?? [] }
        nonmutating set { defaults.set(try? JSONEncoder().encode(newValue), forKey: "hubs") }
    }
    public var lastHubId: String? {
        get { defaults.string(forKey: "lastHubId") }
        nonmutating set { defaults.set(newValue, forKey: "lastHubId") }
    }
    public var defaultShareMode: PlayMode {
        get { defaults.string(forKey: "shareMode").flatMap(PlayMode.init(rawValue:)) ?? .auto }
        nonmutating set { defaults.set(newValue.rawValue, forKey: "shareMode") }
    }

    public func upsert(_ hub: HubRecord) {
        var list = hubs
        if let i = list.firstIndex(where: { $0.id == hub.id }) { list[i] = hub } else { list.append(hub) }
        hubs = list
    }
    public func remove(hubId: String) { hubs = hubs.filter { $0.id != hubId }; if lastHubId == hubId { lastHubId = nil } }
}
