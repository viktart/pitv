import Foundation
import Testing
@testable import PiTVKit

@Test(arguments: [
    ("https://youtu.be/dQw4w9WgXcQ", "https://youtu.be/dQw4w9WgXcQ"),
    ("Watch this: https://youtu.be/abc?t=5 wow", "https://youtu.be/abc?t=5"),
    ("(https://example.com/a.mp4).", "https://example.com/a.mp4"),
    ("see HTTP://Example.com/x\nand https://other.org", "HTTP://Example.com/x"),
])
func extractsFirstURL(_ text: String, _ expected: String) {
    #expect(ShareURL.extract(from: text)?.absoluteString == expected)
}

@Test(arguments: ["", "no link here", "ftp://x.org/a", "youtu.be/abc", "http://"])
func rejectsTextWithoutURL(_ text: String) { #expect(ShareURL.extract(from: text) == nil) }

private let hub = HubRecord(id: "h", name: "Pi TV", host: "pitv.local")

private func store(token: String? = "tok") -> InMemoryTokenStore {
    let s = InMemoryTokenStore(); if let token { try? s.saveToken(token, hubId: "h") }; return s
}

private func response(_ code: Int, _ body: String, _ req: URLRequest) -> (Data, HTTPURLResponse) {
    (Data(body.utf8), HTTPURLResponse(url: req.url!, statusCode: code, httpVersion: nil, headerFields: nil)!)
}

@Test func postsPlayWithBearerAndShareSource() async {
    let seen = LockedBox<URLRequest?>(nil)
    let svc = ShareService(tokens: store()) { req in
        seen.value = req
        return response(202, #"{"result":"starting","item_id":"q_1","normalized_url":"https://www.youtube.com/watch?v=x"}"#, req)
    }
    let out = await svc.send(url: URL(string: "https://youtu.be/x")!, mode: .queue, to: hub)
    guard case .sent(let r) = out else { Issue.record("expected sent"); return }
    #expect(r.result == "starting")
    #expect(seen.value?.url?.path == "/api/v1/play")
    #expect(seen.value?.value(forHTTPHeaderField: "Authorization") == "Bearer tok")
    let body = String(decoding: seen.value?.httpBody ?? Data(), as: UTF8.self)
    #expect(body.contains(#""source":"share-ios""#) && body.contains(#""mode":"queue""#))
}

@Test func missingTokenOr401MeansRepair() async {
    let url = URL(string: "https://youtu.be/x")!
    #expect(await ShareService(tokens: store(token: nil)).send(url: url, mode: .auto, to: hub) == .needsRepair)
    let svc = ShareService(tokens: store()) { req in response(401, #"{"error":{"code":"unauthorized","message":"no"}}"#, req) }
    #expect(await svc.send(url: url, mode: .auto, to: hub) == .needsRepair)
}

@Test func hubRejectionIsReportedWithoutRetry() async {
    let calls = LockedBox(0)
    let svc = ShareService(tokens: store()) { req in
        calls.value += 1
        return response(422, #"{"error":{"code":"unsupported_url","message":"This link cannot be played"}}"#, req)
    }
    #expect(await svc.send(url: URL(string: "https://x.org")!, mode: .now, to: hub) == .rejected("This link cannot be played"))
    #expect(calls.value == 1)
}

@Test func unreachableHubRetriesThenReResolvesOnceThenSucceeds() async {
    let hosts = LockedBox<[String]>([])
    let svc = ShareService(tokens: store(), fetch: { req in
        hosts.value.append(req.url!.host!)
        if req.url!.host == "pitv.local" { throw URLError(.cannotFindHost) }
        return response(202, #"{"result":"starting"}"#, req)
    }, budget: .seconds(2), retryDelay: .milliseconds(5))
    let out = await svc.send(url: URL(string: "https://youtu.be/x")!, mode: .auto, to: hub) { HubRecord(id: "h", name: "Pi TV", host: "192.168.1.9") }
    if case .sent = out {} else { Issue.record("expected sent, got \(out)") }
    #expect(hosts.value == ["pitv.local", "192.168.1.9"])
}

@Test func givesUpAfterTheBudget() async {
    let svc = ShareService(tokens: store(), fetch: { _ in throw URLError(.timedOut) }, budget: .milliseconds(60), retryDelay: .milliseconds(10))
    #expect(await svc.send(url: URL(string: "https://youtu.be/x")!, mode: .auto, to: hub) == .unreachable)
}

@Test func devicesRevokeAndStatusHelpers() async throws {
    let calls = LockedBox<[String]>([])
    let http = HubHTTP(base: URL(string: "http://h:8765")!, token: "t") { req in
        calls.value.append("\(req.httpMethod ?? "") \(req.url!.path)")
        let path = req.url!.path
        let body = path.hasSuffix("devices") ? #"{"devices":[{"id":"d1","name":"Pixel","platform":"android","paired_at":1,"last_seen":null,"is_self":false}]}"#
            : path.hasSuffix("status") ? #"{"hub_version":"0.1.0","uptime_s":5,"ips":[],"load":[]}"# : ""
        return (Data(body.utf8), HTTPURLResponse(url: req.url!, statusCode: req.httpMethod == "DELETE" ? 204 : 200, httpVersion: nil, headerFields: nil)!)
    }
    #expect(try await http.devices().first?.name == "Pixel")
    try await http.revoke(deviceId: "d1")
    #expect(try await http.systemStatus().hubVersion == "0.1.0")
    #expect(calls.value == ["GET /api/v1/devices", "DELETE /api/v1/devices/d1", "GET /api/v1/system/status"])
}

@Test func pinningFingerprintMatchesTheHubFormat() {
    // sha256("abc") in the hub's colon-separated lower-case hex format
    let fp = CertificatePinning.fingerprint(der: Data("abc".utf8))
    #expect(fp == "ba:78:16:bf:8f:01:cf:ea:41:41:40:de:5d:ae:22:23:b0:03:61:a3:96:17:7a:9c:b4:10:ff:61:f2:00:15:ad")
    #expect(CertificatePinning.matches(der: Data("abc".utf8), pinned: fp.uppercased()))
    #expect(!CertificatePinning.matches(der: Data("abd".utf8), pinned: fp))
}

@Test func pinnedHubRecordsUseHttpsAndWss() {
    let plain = HubRecord(id: "h", name: "Pi TV", host: "pitv.local")
    #expect(plain.httpBase.scheme == "http" && plain.wsURL.scheme == "ws")
    let tls = HubRecord(id: "h", name: "Pi TV", host: "pitv.local", tlsFingerprint: "aa")
    #expect(tls.httpBase.scheme == "https" && tls.wsURL.scheme == "wss")
    // old stored records without the field still decode
    let old = try? JSONDecoder().decode(HubRecord.self, from: Data(#"{"id":"h","name":"n","host":"x","port":8765}"#.utf8))
    #expect(old?.tlsFingerprint == nil)
}
