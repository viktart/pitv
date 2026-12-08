import Foundation
import Observation
import PiTVKit

enum PairingStage: Equatable {
    case idle
    case entering(pairingId: String, expiresIn: Int)
    case invalid(attemptsLeft: Int?)
    case expired
    case locked(seconds: Int)
    case failed(String)
}

@MainActor
@Observable
final class AppModel {
    private(set) var hubs: [HubRecord]
    private(set) var current: HubRecord?
    private(set) var connection: ConnectionState = .offline
    private(set) var hubState: HubState?
    private(set) var discovered: [DiscoveredHub] = []
    private(set) var pairing: PairingStage = .idle
    var revokedNotice = false

    private let tokens: TokenStore
    private let prefs: PrefsStore
    private var client: HubClient?
    private var tasks: [Task<Void, Never>] = []
    private let discovery = HubDiscovery()

    init(tokens: TokenStore? = nil, prefs: PrefsStore? = nil) {
        let info = Bundle.main.infoDictionary
        let group = info?["PiTVKeychainGroup"] as? String
        self.tokens = tokens ?? KeychainTokenStore(accessGroup: group.flatMap { $0.hasPrefix("$") ? nil : $0 })
        self.prefs = prefs ?? PrefsStore(suite: info?["PiTVAppGroup"] as? String)
        self.hubs = self.prefs.hubs
        self.current = self.prefs.lastHubId.flatMap { id in self.prefs.hubs.first { $0.id == id } }
    }

    var isPaired: Bool { current.flatMap { tokens.token(hubId: $0.id) } != nil }

    // MARK: discovery

    func startDiscovery() {
        tasks.append(Task { [weak self] in
            guard let stream = self?.discovery.hubs() else { return }
            for await list in stream { self?.discovered = list }
        })
    }

    func addManual(_ text: String) async throws {
        let hub = try await HubListing.probe(text)
        discovered = HubListing.dedupe(discovered + [hub])
    }

    // MARK: pairing

    private var pairingHub: DiscoveredHub?

    func beginPairing(with hub: DiscoveredHub, deviceName: String) async {
        pairingHub = hub
        let http = HubHTTP(base: URL(string: "http://\(hub.host):\(hub.port)")!)
        do {
            let info = try await http.info()
            guard Compatibility.check(info) == .ok else { pairing = .failed("Incompatible hub. Update the app or the hub."); return }
            let r = try await http.pairStart(PairStartRequest(deviceName: deviceName, platform: "ios"))
            pairing = .entering(pairingId: r.pairingId, expiresIn: r.expiresIn)
        } catch { pairing = .failed(Self.describe(error)) }
    }

    func confirmPairing(code: String) async {
        guard case .entering(let pid, _) = pairing, let hub = pairingHub else { return }
        let http = HubHTTP(base: URL(string: "http://\(hub.host):\(hub.port)")!)
        do {
            let r = try await http.pairConfirm(PairConfirmRequest(pairingId: pid, code: code))
            let record = HubRecord(id: r.hub.id, name: r.hub.name, host: hub.host, port: hub.port)
            try tokens.saveToken(r.token, hubId: record.id)
            prefs.upsert(record); prefs.lastHubId = record.id
            hubs = prefs.hubs; current = record; pairing = .idle
            connect()
        } catch let HubClientError.hub(e) {
            switch e.code {
            case "invalid_code": pairing = .invalid(attemptsLeft: e.details?["attempts_left"]?.intValue)
            case "expired": pairing = .expired
            case "locked": pairing = .locked(seconds: e.details?["retry_after"]?.intValue ?? 60)
            default: pairing = .failed(e.message)
            }
        } catch { pairing = .failed(Self.describe(error)) }
    }

    func cancelPairing() { pairing = .idle; pairingHub = nil }

    // MARK: connection

    func connect() {
        disconnect()
        guard let hub = current, let token = tokens.token(hubId: hub.id) else { return }
        let c = HubClient(url: hub.wsURL, token: token)
        client = c
        tasks.append(Task { [weak self] in
            for await s in await c.states() {
                self?.connection = s
                if s == .revoked { self?.handleRevoked() }
            }
        })
        tasks.append(Task { [weak self] in
            for await e in await c.events() { self?.apply(e) }
        })
        Task { await c.start() }
    }

    func disconnect() {
        tasks.forEach { $0.cancel() }; tasks = []
        let c = client; client = nil
        Task { await c?.stop() }
        connection = .offline
    }

    private func handleRevoked() {
        if let hub = current { tokens.deleteToken(hubId: hub.id) }
        revokedNotice = true
        disconnect()
    }

    private func apply(_ e: HubEvent) {
        guard var s = hubState else { return }
        switch e {
        case .playback(let p): s.playback = p
        case .volume(let v): s.volume = v
        case .foreground(let f): s.foreground = f
        case .tv(let t): s.tv = t
        case .mirroring(let m): s.mirroring = m
        default: break
        }
        hubState = s
    }

    func send(_ cmd: String, _ args: JSONValue = .object([:])) async -> Result<Ack, Error> {
        guard let client else { return .failure(HubClientError.disconnected) }
        do { return .success(try await client.send(cmd, args)) } catch { return .failure(error) }
    }

    static func describe(_ error: Error) -> String {
        if case HubClientError.hub(let e) = error { return e.message }
        return "Could not reach the hub. Check Wi-Fi and Local Network permission."
    }
}
