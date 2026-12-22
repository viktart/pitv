import XCTest

/// Talks to the witness on the Mac (tools/e2e/run.py). Blocking calls: they run on the test's thread.
struct E2EWitness {
    let base: URL
    let token: String
    var videoURL: String { (hello?["url"] as? String) ?? "https://www.youtube.com/watch?v=aqz-KE-bpKQ" }
    var queueURL: String { (hello?["queue_url"] as? String) ?? "https://www.youtube.com/watch?v=eRsGyueVLvQ" }
    private var hello: [String: Any]? { call("GET", "/v1/hello").body }

    struct Volume { let percent: Int?; let muted: Bool }

    func call(_ method: String, _ path: String, query: [String: String] = [:], body: [String: Any]? = nil,
              timeout: TimeInterval = 30) -> (status: Int, body: [String: Any]?) {
        var comps = URLComponents(url: base.appendingPathComponent(path), resolvingAgainstBaseURL: false)!
        if !query.isEmpty { comps.queryItems = query.map { URLQueryItem(name: $0.key, value: $0.value) } }
        var req = URLRequest(url: comps.url!, timeoutInterval: timeout)
        req.httpMethod = method
        req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        if let body {
            req.httpBody = try? JSONSerialization.data(withJSONObject: body)
            req.setValue("application/json", forHTTPHeaderField: "content-type")
        }
        final class Box: @unchecked Sendable { var status = 0; var body: [String: Any]? }
        let done = DispatchSemaphore(value: 0)
        let box = Box()
        URLSession.shared.dataTask(with: req) { data, resp, _ in
            box.status = (resp as? HTTPURLResponse)?.statusCode ?? 0
            box.body = data.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
            done.signal()
        }.resume()
        done.wait()
        return (box.status, box.body)
    }

    /// The runner app needs the Local Network permission to reach the Mac: accept the prompt the first time.
    func waitReachable(allowLocalNetwork: () -> Void) throws {
        for _ in 0..<30 {
            if call("GET", "/v1/hello", timeout: 3).status == 200 { return }
            allowLocalNetwork()
            Thread.sleep(forTimeInterval: 1)
        }
        throw XCTSkip("the iPhone cannot reach the test server on the Mac: turn on Settings → Privacy & Security → Local Network → PiTVUITests-Runner")
    }

    func step(_ name: String, _ status: String, _ detail: String = "", screenshot: Bool = false) {
        _ = call("POST", "/v1/step", body: ["platform": "iOS", "name": name, "status": status, "detail": detail, "screenshot": screenshot])
    }

    func cursor() -> Int { (call("GET", "/v1/cursor").body?["seq"] as? Int) ?? 0 }

    func openProbe(_ caption: String) -> Bool {
        (call("POST", "/v1/probe", body: ["op": "open", "caption": caption]).body?["focused"] as? Bool) ?? false
    }

    func waitTV(_ filters: [String: String], since: Int, timeout: TimeInterval) -> (event: [String: Any]?, seen: String) {
        var q = filters
        q["since"] = String(since)
        q["timeout"] = String(timeout)
        let r = call("GET", "/v1/wait", query: q, timeout: timeout + 15)
        if r.status == 200 { return (r.body?["event"] as? [String: Any], "") }
        let seen = (r.body?["seen"] as? [[String: Any]] ?? []).map { e in
            [e["kind"], e["code"], e["value"], e["name"], e["text"], e["button"]].compactMap { $0.map { "\($0)" } }.joined(separator: " ")
        }
        return (nil, "[" + seen.joined(separator: "; ") + "]")
    }

    func events(since: Int, kind: String) -> [[String: Any]] {
        (call("GET", "/v1/events", query: ["since": String(since), "kind": kind]).body?["events"] as? [[String: Any]]) ?? []
    }

    func waitHub(_ path: String, _ cond: [String: String], timeout: TimeInterval) -> (Bool, Any?) {
        var q = cond
        q["path"] = path
        q["timeout"] = String(timeout)
        let r = call("GET", "/v1/hub/wait", query: q, timeout: timeout + 15)
        return (r.status == 200, r.body?["value"] ?? r.body?["last"])
    }

    func hubState() -> [String: Any]? { call("GET", "/v1/hub/state").body }

    func hubValue(_ path: String) -> Any? {
        path.split(separator: ".").reduce(hubState() as Any?) { ($0 as? [String: Any])?[String($1)] }
    }

    func hubDouble(_ path: String) -> Double? { hubValue(path) as? Double ?? (hubValue(path) as? Int).map(Double.init) }
    func hubBool(_ path: String) -> Bool? { hubValue(path) as? Bool }

    @discardableResult
    func hubCmd(_ cmd: String, _ args: [String: Any]) -> [String: Any]? { call("POST", "/v1/hub/cmd", body: ["cmd": cmd, "args": args], timeout: 60).body }

    func markPlayed() { _ = call("POST", "/v1/played") }

    func piVolume() -> Volume? {
        guard let b = call("GET", "/v1/pi/volume").body else { return nil }
        return Volume(percent: b["percent"] as? Int, muted: b["muted"] as? Bool ?? false)
    }

    /// The MPRIS PlaybackStatus of a program's media session on the Pi: "Playing", "Paused", "Stopped" or "none".
    func piMedia(_ name: String) -> String { (call("GET", "/v1/pi/media", query: ["name": name]).body?["status"] as? String) ?? "none" }

    func piProc(_ name: String) -> Bool { (call("GET", "/v1/pi/proc", query: ["name": name]).body?["running"] as? Bool) ?? false }

    /// Plays the page-video test page (E13-S11) in Brave on the TV; true once the hub sees its video.
    func openPageVideo() -> Bool { call("POST", "/v1/pi/page-video/open", timeout: 150).body?["ready"] as? Bool == true }

    func closePageVideo() { _ = call("POST", "/v1/pi/page-video/close", timeout: 60) }

    /// The subtitle track the page itself has switched on, as the extension reports it to the hub.
    func pageSubtitle() -> String? {
        let video = call("GET", "/v1/pi/page-video", timeout: 30).body?["video"] as? [String: Any]
        let subtitles = (video?["tracks"] as? [String: Any])?["subtitles"] as? [[String: Any]]
        return subtitles?.first { $0["selected"] as? Bool == true }?["label"] as? String
    }

    func pairingCode() -> String? { call("GET", "/v1/pi/pairing-code", query: ["timeout": "15"], timeout: 30).body?["code"] as? String }

    func restartHub() -> (up: Bool, seconds: Double) {
        let b = call("POST", "/v1/pi/restart-hub", timeout: 90).body
        return ((b?["up"] as? Bool) ?? false, (b?["seconds"] as? Double) ?? 0)
    }

    func revokeSelf() { _ = call("POST", "/v1/pi/revoke", body: ["role": "ios"]) }
}
