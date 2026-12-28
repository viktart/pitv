import Foundation

/// HTTP helpers with Bearer auth. The session is injectable for tests.
public struct HubHTTP: Sendable {
    public typealias Fetch = @Sendable (URLRequest) async throws -> (Data, HTTPURLResponse)

    public let base: URL
    public let token: String?
    private let fetch: Fetch

    public init(base: URL, token: String? = nil, fetch: @escaping Fetch = HubHTTP.urlSessionFetch) {
        self.base = base; self.token = token; self.fetch = fetch
    }

    public static let urlSessionFetch: Fetch = fetch(using: .shared)

    /// Fetch through a session that pins the hub's certificate fingerprint (nil = default trust, plain http).
    public static func pinned(_ fingerprint: String?) -> Fetch { fingerprint == nil ? urlSessionFetch : fetch(using: CertificatePinning.session(pinned: fingerprint)) }

    private static func fetch(using session: URLSession) -> Fetch {
        { req in
            let (data, resp) = try await session.data(for: req)
            guard let http = resp as? HTTPURLResponse else { throw URLError(.badServerResponse) }
            return (data, http)
        }
    }

    public func request<Body: Encodable & Sendable, Out: Decodable>(_ method: String, _ path: String, body: Body?, as: Out.Type) async throws -> Out {
        var req = URLRequest(url: base.appending(path: path), timeoutInterval: 5)
        req.httpMethod = method
        if let token { req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization") }
        if let body { req.httpBody = try JSONEncoder().encode(body); req.setValue("application/json", forHTTPHeaderField: "Content-Type") }
        let (data, http) = try await fetch(req)
        guard (200..<300).contains(http.statusCode) else {
            if let env = try? JSONDecoder().decode(ApiErrorEnvelope.self, from: data) { throw HubClientError.hub(env.error) }
            throw HubClientError.hub(ApiErrorBody(code: "http_\(http.statusCode)", message: "HTTP \(http.statusCode)", details: nil))
        }
        return try JSONDecoder().decode(Out.self, from: data)
    }

    public func get<Out: Decodable>(_ path: String, as: Out.Type) async throws -> Out {
        try await request("GET", path, body: Optional<EmptyBody>.none, as: Out.self)
    }

    public struct EmptyBody: Codable, Sendable {}

    /// Whether `item.thumbnail` is a picture the hub itself serves (the YouTube app's, E13-S12) and not a web address.
    public static func isHubPicture(_ thumbnail: String) -> Bool { thumbnail.hasPrefix("/api/v1/artwork/") }

    /// A picture at a path on the hub, fetched with this phone's token. Only artwork paths: the token goes nowhere else.
    public func picture(_ path: String) async throws -> Data {
        guard Self.isHubPicture(path) else { throw URLError(.badURL) }
        var req = URLRequest(url: base.appending(path: String(path.dropFirst())), timeoutInterval: 8)
        if let token { req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization") }
        let (data, http) = try await fetch(req)
        guard (200..<300).contains(http.statusCode) else { throw URLError(.badServerResponse) }
        return data
    }

    public func state() async throws -> HubState { try await get("api/v1/state", as: HubState.self) }
    public func info() async throws -> HubInfo { try await get("api/v1/info", as: HubInfo.self) }
    public func apps() async throws -> [AppTile] { try await get("api/v1/apps", as: AppsResponse.self).apps }
    public func actions() async throws -> [QuickAction] { try await get("api/v1/actions", as: ActionsResponse.self).actions }
    public func pairStart(_ r: PairStartRequest) async throws -> PairStartResponse { try await request("POST", "api/v1/pair/start", body: r, as: PairStartResponse.self) }
    public func pairConfirm(_ r: PairConfirmRequest) async throws -> PairConfirmResponse { try await request("POST", "api/v1/pair/confirm", body: r, as: PairConfirmResponse.self) }
    public func devices() async throws -> [PairedDevice] { try await get("api/v1/devices", as: DevicesResponse.self).devices }
    public func systemStatus() async throws -> SystemStatus { try await get("api/v1/system/status", as: SystemStatus.self) }

    public func revoke(deviceId: String) async throws {
        var req = URLRequest(url: base.appending(path: "api/v1/devices/\(deviceId)"), timeoutInterval: 5)
        req.httpMethod = "DELETE"
        if let token { req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization") }
        let (data, http) = try await fetch(req)
        guard (200..<300).contains(http.statusCode) else {
            if let env = try? JSONDecoder().decode(ApiErrorEnvelope.self, from: data) { throw HubClientError.hub(env.error) }
            throw HubClientError.hub(ApiErrorBody(code: "http_\(http.statusCode)", message: "HTTP \(http.statusCode)", details: nil))
        }
    }

    public func play(_ r: PlayRequest) async throws -> PlayResponse { try await request("POST", "api/v1/play", body: r, as: PlayResponse.self) }

    /// The choices to offer for a link, in the order to show them (E13-S10). A short timeout: callers fall back to the classic three.
    public func playOptions(for text: String, timeout: TimeInterval = 2) async throws -> PlayOptions {
        var allowed = CharacterSet.alphanumerics
        allowed.insert(charactersIn: "-._~")  // everything else, `&` and `?` included, must be escaped inside the query value
        let query = text.addingPercentEncoding(withAllowedCharacters: allowed) ?? ""
        guard let url = URL(string: base.appending(path: "api/v1/play/options").absoluteString + "?url=" + query) else { throw URLError(.badURL) }
        var req = URLRequest(url: url, timeoutInterval: timeout)
        if let token { req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization") }
        let (data, http) = try await fetch(req)
        guard (200..<300).contains(http.statusCode) else {
            if let env = try? JSONDecoder().decode(ApiErrorEnvelope.self, from: data) { throw HubClientError.hub(env.error) }
            throw HubClientError.hub(ApiErrorBody(code: "http_\(http.statusCode)", message: "HTTP \(http.statusCode)", details: nil))
        }
        return try JSONDecoder().decode(PlayOptions.self, from: data)
    }
}

public enum Compatibility: Equatable, Sendable {
    case ok
    /// The hub needs a newer app (`min_client_api` above ours).
    case updateApp
    /// The hub is older than this app supports.
    case updateHub

    public static let clientApi = 1
    public static let minHubApi = 1

    public static func check(_ info: HubInfo) -> Compatibility {
        if info.minClientApi > clientApi { return .updateApp }
        if info.api < minHubApi { return .updateHub }
        return .ok
    }
}
