import Foundation
import Testing
@testable import PiTVKit

private let helloJSON: String = {
    var url = URL(fileURLWithPath: #filePath)
    for _ in 0..<5 { url.deleteLastPathComponent() }
    let data = try! Data(contentsOf: url.appendingPathComponent("protocol/fixtures/hello.json"))
    return String(decoding: data, as: UTF8.self).replacingOccurrences(of: "\n", with: "")
}()

private func fastTiming() -> HubClientTiming {
    var t = HubClientTiming()
    t.ackTimeout = .milliseconds(300)
    t.pingInterval = .milliseconds(60)
    t.backoffStart = .milliseconds(10)
    t.backoffMax = .milliseconds(40)
    t.pointerInterval = .milliseconds(20)
    return t
}

private func eventually(_ timeout: Duration = .seconds(3), _ cond: @escaping () async -> Bool) async -> Bool {
    let end = ContinuousClock.now + timeout
    while ContinuousClock.now < end {
        if await cond() { return true }
        try? await Task.sleep(for: .milliseconds(5))
    }
    return false
}

private func expectEventually(_ cond: @escaping () async -> Bool, sourceLocation: SourceLocation = #_sourceLocation) async {
    let ok = await eventually(.seconds(3), cond)
    #expect(ok, "condition not reached in time", sourceLocation: sourceLocation)
}

private func makeClient(_ server: FakeHubServer, timing: HubClientTiming = fastTiming()) -> HubClient {
    HubClient(url: URL(string: "ws://pitv.local:8765/api/v1/ws")!, token: "tkn", transport: FakeTransport(server: server), timing: timing)
}

/// The fake hub greets every new connection with `hello` and acks every `cmd`.
private func autoServer() async -> FakeHubServer {
    let s = FakeHubServer()
    await s.setOnSend { text in
        guard let obj = try? JSONSerialization.jsonObject(with: Data(text.utf8)) as? [String: Any], obj["t"] as? String == "cmd", let id = obj["id"] as? Int else { return [] }
        return [#"{"t":"ack","id":\#(id),"ok":true,"result":{"echo":"\#(obj["cmd"] as? String ?? "")"}}"#]
    }
    return s
}

@Test func connectsHandlesHelloAndStreamsEvents() async throws {
    let server = await autoServer()
    let client = makeClient(server)
    let events = await client.events()
    await client.start()
    await expectEventually { await client.state != .offline }
    await server.push(helloJSON)
    await expectEventually { await client.state == .connected }
    let did = await client.hello?.deviceId
    #expect(did == "d_1a2b3c4d5e6f")
    await server.push(#"{"t":"evt","evt":"volume","data":{"level":10,"muted":false,"sink":null}}"#)
    var it = events.makeAsyncIterator()
    guard case .volume(let v) = await it.next() else { Issue.record("expected volume event"); return }
    #expect(v.level == 10)
    await client.stop()
    let st = await client.state
    #expect(st == .offline)
}

@Test func sendReturnsTheAck() async throws {
    let server = await autoServer()
    let client = makeClient(server)
    await client.start()
    await expectEventually { await server.connects == 1 }
    await server.push(helloJSON)
    await expectEventually { await client.state == .connected }
    let ack = try await client.send("volume", .object(["op": "step", "value": 5]))
    #expect(ack.ok && ack.result?["echo"]?.stringValue == "volume")
    await client.stop()
}

@Test func commandErrorsSurfaceAsHubError() async throws {
    let server = FakeHubServer()
    await server.setOnSend { text in
        let id = (try? JSONSerialization.jsonObject(with: Data(text.utf8)) as? [String: Any])?["id"] as? Int ?? 0
        return [#"{"t":"ack","id":\#(id),"ok":false,"error":{"code":"not_found","message":"Nothing is playing"}}"#]
    }
    let client = makeClient(server)
    await client.start()
    await expectEventually { await server.connects == 1 }
    await server.push(helloJSON)
    await expectEventually { await client.state == .connected }
    do { _ = try await client.send("playback", .object(["op": "pause"])); Issue.record("expected error") }
    catch let HubClientError.hub(e) { #expect(e.code == "not_found") }
    await client.stop()
}

@Test func unackedCommandTimesOut() async throws {
    let server = FakeHubServer() // never acks
    let client = makeClient(server)
    await client.start()
    await expectEventually { await server.connects == 1 }
    await server.push(helloJSON)
    await expectEventually { await client.state == .connected }
    do { _ = try await client.send("key", .object(["key": "up"])); Issue.record("expected timeout") }
    catch { #expect(error as? HubClientError == .timeout) }
    await client.stop()
}

@Test func sendWhileDisconnectedFailsImmediately() async throws {
    let client = makeClient(FakeHubServer())
    do { _ = try await client.send("key"); Issue.record("expected error") }
    catch { #expect(error as? HubClientError == .disconnected) }
}

@Test func dropFailsPendingCommandsReconnectsAndNeverReplays() async throws {
    let server = FakeHubServer() // never acks, so the command stays pending
    let client = makeClient(server, timing: { var t = fastTiming(); t.ackTimeout = .seconds(5); return t }())
    await client.start()
    await expectEventually { await server.connects == 1 }
    await server.push(helloJSON)
    await expectEventually { await client.state == .connected }
    async let result: Ack? = try? await client.send("key", .object(["key": "ok"]))
    await expectEventually { await server.sent.contains { $0.contains(#""cmd":"key""#) } }
    await server.drop()
    let r = await result
    #expect(r == nil) // failed with "disconnected"
    await expectEventually { await server.connects == 2 }
    await server.push(helloJSON)
    await expectEventually { await client.state == .connected }
    let keyCommands = await server.sent.filter { $0.contains(#""cmd":"key""#) }
    #expect(keyCommands.count == 1, "the pending command must not be replayed")
    await client.stop()
}

@Test func reconnectBacksOffUntilTheHubIsBack() async throws {
    let server = FakeHubServer()
    await server.setFailNextConnects(3)
    let client = makeClient(server)
    await client.start()
    await expectEventually { await server.connects >= 4 }
    await server.push(helloJSON)
    await expectEventually { await client.state == .connected }
    await client.stop()
}

@Test func closeCode4401MarksRevokedAndStopsReconnecting() async throws {
    let server = FakeHubServer()
    let client = makeClient(server)
    await client.start()
    await expectEventually { await server.connects == 1 }
    await server.push(helloJSON)
    await expectEventually { await client.state == .connected }
    await server.drop(code: 4401)
    await expectEventually { await client.state == .revoked }
    try await Task.sleep(for: .milliseconds(150))
    let c = await server.connects
    #expect(c == 1)
    await client.stop()
}

@Test func deviceRevokedEventForThisDeviceMarksRevoked() async throws {
    let server = FakeHubServer()
    let client = makeClient(server)
    await client.start()
    await expectEventually { await server.connects == 1 }
    await server.push(helloJSON)
    await expectEventually { await client.state == .connected }
    await server.push(#"{"t":"evt","evt":"device_revoked","data":{"device_id":"d_1a2b3c4d5e6f"}}"#)
    await expectEventually { await client.state == .revoked }
    await client.stop()
}

@Test func pingsAreSentPeriodically() async throws {
    let server = FakeHubServer()
    let client = makeClient(server)
    await client.start()
    await expectEventually { await server.connects == 1 }
    await server.push(helloJSON)
    await expectEventually { await server.sent.filter { $0.contains(#""t":"ping""#) }.count >= 2 }
    await client.stop()
}

@Test func pointerMovesAreCoalescedButNotLost() async throws {
    let server = FakeHubServer()
    let client = makeClient(server)
    await client.start()
    await expectEventually { await server.connects == 1 }
    await server.push(helloJSON)
    await expectEventually { await client.state == .connected }
    for _ in 0..<200 { await client.movePointer(dx: 1, dy: 0.5) }
    await expectEventually {
        let total = await server.sent.compactMap { s -> Double? in
            guard let o = try? JSONSerialization.jsonObject(with: Data(s.utf8)) as? [String: Any], o["t"] as? String == "m" else { return nil }
            return o["dx"] as? Double
        }.reduce(0, +)
        return total == 200
    }
    let moves = await server.sent.filter { $0.contains(#""t":"m""#) }.count
    #expect(moves < 200 && moves >= 1)
    await client.stop()
}

@Test func buttonFlushesPendingMotionFirst() async throws {
    let server = FakeHubServer()
    var t = fastTiming(); t.pointerInterval = .seconds(10)
    let client = makeClient(server, timing: t)
    await client.start()
    await expectEventually { await server.connects == 1 }
    await server.push(helloJSON)
    await expectEventually { await client.state == .connected }
    await client.movePointer(dx: 5, dy: 5)
    await client.button(.left, .click)
    let sent = await server.sent.filter { $0.contains(#""t":"m""#) || $0.contains(#""t":"b""#) }
    #expect(sent.count == 2 && sent[0].contains(#""t":"m""#) && sent[1].contains(#""t":"b""#))
    await client.stop()
}

// MARK: HTTP + compatibility

@Test func httpHelpersSendBearerAndMapErrors() async throws {
    let captured = LockedBox<URLRequest?>(nil)
    let http = HubHTTP(base: URL(string: "http://pitv.local:8765")!, token: "secret") { req in
        captured.value = req
        let resp = HTTPURLResponse(url: req.url!, statusCode: req.url!.path.hasSuffix("apps") ? 200 : 401, httpVersion: nil, headerFields: nil)!
        let body = req.url!.path.hasSuffix("apps")
            ? #"{"apps":[{"id":"youtube","title":"YouTube","icon":"smart_display","kind":"command","running":false}]}"#
            : #"{"error":{"code":"unauthorized","message":"Bad token"}}"#
        return (Data(body.utf8), resp)
    }
    let apps = try await http.apps()
    #expect(apps.first?.id == "youtube")
    #expect(captured.value?.value(forHTTPHeaderField: "Authorization") == "Bearer secret")
    do { _ = try await http.info(); Issue.record("expected error") }
    catch let HubClientError.hub(e) { #expect(e.code == "unauthorized") }
}

@Test func compatibilityCheck() {
    func info(api: Int, min: Int) -> HubInfo { HubInfo(id: "x", name: "n", api: api, version: "1", minClientApi: min, tls: false) }
    #expect(Compatibility.check(info(api: 1, min: 1)) == .ok)
    #expect(Compatibility.check(info(api: 2, min: 2)) == .updateApp)
    #expect(Compatibility.check(info(api: 0, min: 1)) == .updateHub)
}

final class LockedBox<T>: @unchecked Sendable {
    private let lock = NSLock()
    private var _value: T
    init(_ v: T) { _value = v }
    var value: T { get { lock.withLock { _value } } set { lock.withLock { _value = newValue } } }
}
