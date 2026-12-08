import Foundation

public enum ShareURL {
    /// First http(s) URL in a string (share sheets sometimes hand over "Title https://…"). Trailing punctuation is trimmed.
    public static func extract(from text: String) -> URL? {
        guard let regex = try? NSRegularExpression(pattern: #"https?://[^\s<>"']+"#, options: [.caseInsensitive]) else { return nil }
        let ns = text as NSString
        guard let m = regex.firstMatch(in: text, range: NSRange(location: 0, length: ns.length)) else { return nil }
        var s = ns.substring(with: m.range)
        while let last = s.last, ".,;:!?)]}>".contains(last) { s.removeLast() }
        guard let url = URL(string: s), url.host != nil else { return nil }
        return url
    }
}

public enum ShareOutcome: Equatable, Sendable {
    case sent(PlayResponse)
    case needsRepair            // 401
    case unreachable            // after retries
    case rejected(String)       // hub said no (e.g. unsupported_url)
}

/// Sends a shared URL to the hub with the extension's retry policy: errors that look like "hub not reachable" are
/// retried (re-resolving the hub through `resolve` once) for up to `budget`.
public struct ShareService: Sendable {
    public var tokens: TokenStore
    public var fetch: HubHTTP.Fetch
    public var budget: Duration
    public var retryDelay: Duration

    public init(tokens: TokenStore, fetch: @escaping HubHTTP.Fetch = HubHTTP.urlSessionFetch, budget: Duration = .seconds(10), retryDelay: Duration = .milliseconds(500)) {
        self.tokens = tokens; self.fetch = fetch; self.budget = budget; self.retryDelay = retryDelay
    }

    /// `resolve` is called once after the first failure to refresh the hub address (mDNS); return nil to keep the old one.
    public func send(url: URL, mode: PlayMode, to hub: HubRecord, resolve: (@Sendable () async -> HubRecord?)? = nil) async -> ShareOutcome {
        guard let token = tokens.token(hubId: hub.id) else { return .needsRepair }
        var target = hub
        var resolved = false
        let deadline = ContinuousClock.now + budget
        while true {
            let http = HubHTTP(base: target.httpBase, token: token, fetch: target.tlsFingerprint == nil ? fetch : HubHTTP.pinned(target.tlsFingerprint))
            do {
                return .sent(try await http.play(PlayRequest(url: url.absoluteString, mode: mode, source: "share-ios")))
            } catch HubClientError.hub(let e) {
                if e.code == "unauthorized" { return .needsRepair }
                return .rejected(e.message)
            } catch {
                if !resolved, let resolve { resolved = true; if let fresh = await resolve() { target = fresh } }
                if ContinuousClock.now >= deadline { return .unreachable }
                try? await Task.sleep(for: retryDelay)
            }
        }
    }
}
