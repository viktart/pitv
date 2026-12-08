import Foundation
import Network

public struct DiscoveredHub: Equatable, Sendable, Identifiable {
    public var id: String        // TXT "id"; falls back to the service name
    public var name: String
    public var host: String
    public var port: Int
    public var version: String?
    public init(id: String, name: String, host: String, port: Int, version: String? = nil) {
        self.id = id; self.name = name; self.host = host; self.port = port; self.version = version
    }
}

public enum HubListing {
    /// Deduplicate by hub id (a hub can be seen on several interfaces); the first entry wins, ordering is stable.
    public static func dedupe(_ hubs: [DiscoveredHub]) -> [DiscoveredHub] {
        var seen = Set<String>()
        return hubs.filter { seen.insert($0.id).inserted }
    }

    /// Parses `host[:port]` typed by the user.
    public static func parseManual(_ text: String) -> (host: String, port: Int)? {
        let t = text.trimmingCharacters(in: .whitespaces)
        guard !t.isEmpty, !t.contains("/"), !t.contains(" ") else { return nil }
        let parts = t.split(separator: ":", omittingEmptySubsequences: false)
        switch parts.count {
        case 1: return (String(parts[0]), 8765)
        case 2:
            guard let p = Int(parts[1]), (1...65535).contains(p), !parts[0].isEmpty else { return nil }
            return (String(parts[0]), p)
        default: return nil
        }
    }

    /// Validates a manually entered address through `/info`.
    public static func probe(_ text: String, fetch: @escaping HubHTTP.Fetch = HubHTTP.urlSessionFetch) async throws -> DiscoveredHub {
        guard let (host, port) = parseManual(text) else { throw HubClientError.hub(.init(code: "invalid_args", message: "Enter host or host:port", details: nil)) }
        let http = HubHTTP(base: URL(string: "http://\(host):\(port)")!, fetch: fetch)
        let info = try await http.info()
        return DiscoveredHub(id: info.id, name: info.name, host: host, port: port, version: info.version)
    }
}

/// Bonjour browsing for `_pitv._tcp` with TXT records (`id`, `api`, `ver`). Needs Local Network permission on iOS.
public final class HubDiscovery: @unchecked Sendable {
    public static let serviceType = "_pitv._tcp"
    private var browser: NWBrowser?
    private let queue = DispatchQueue(label: "pitv.discovery")

    public init() {}

    /// Streams the current list of hubs (deduplicated) whenever it changes. Endpoints are resolved to host:port with a short connection probe.
    public func hubs() -> AsyncStream<[DiscoveredHub]> {
        AsyncStream { cont in
            let params = NWParameters()
            params.includePeerToPeer = false
            let b = NWBrowser(for: .bonjourWithTXTRecord(type: Self.serviceType, domain: nil), using: params)
            b.browseResultsChangedHandler = { results, _ in
                Task {
                    var list: [DiscoveredHub] = []
                    for r in results { if let h = await Self.resolve(r) { list.append(h) } }
                    cont.yield(HubListing.dedupe(list.sorted { $0.name < $1.name }))
                }
            }
            b.start(queue: queue)
            browser = b
            cont.onTermination = { [weak self] _ in self?.browser?.cancel(); self?.browser = nil }
        }
    }

    static func txt(_ r: NWBrowser.Result) -> [String: String] {
        guard case .bonjour(let record) = r.metadata else { return [:] }
        return record.dictionary
    }

    static func resolve(_ r: NWBrowser.Result) async -> DiscoveredHub? {
        guard case .service(let name, _, _, _) = r.endpoint else { return nil }
        let txt = txt(r)
        let conn = NWConnection(to: r.endpoint, using: .tcp)
        return await withCheckedContinuation { (cont: CheckedContinuation<DiscoveredHub?, Never>) in
            let once = Once()
            conn.stateUpdateHandler = { state in
                switch state {
                case .ready:
                    if case .hostPort(let host, let port)? = conn.currentPath?.remoteEndpoint, once.fire() {
                        var h = "\(host)"
                        if let pct = h.firstIndex(of: "%") { h = String(h[..<pct]) }
                        cont.resume(returning: DiscoveredHub(id: txt["id"] ?? name, name: name, host: h, port: Int(port.rawValue), version: txt["ver"]))
                    } else if once.fire() { cont.resume(returning: nil) }
                    conn.cancel()
                case .failed, .cancelled: if once.fire() { cont.resume(returning: nil) }
                default: break
                }
            }
            conn.start(queue: .global())
            DispatchQueue.global().asyncAfter(deadline: .now() + 3) { if once.fire() { conn.cancel(); cont.resume(returning: nil) } }
        }
    }
}

private final class Once: @unchecked Sendable {
    private let lock = NSLock(); private var done = false
    func fire() -> Bool { lock.withLock { if done { return false }; done = true; return true } }
}
