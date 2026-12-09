import Foundation
import Testing
@testable import PiTVKit

private let helloFrame: String = {
    var url = URL(fileURLWithPath: #filePath)
    for _ in 0..<5 { url.deleteLastPathComponent() }
    let data = try! Data(contentsOf: url.appendingPathComponent("protocol/fixtures/hello.json"))
    return String(decoding: data, as: UTF8.self).replacingOccurrences(of: "\n", with: "")
}()

private let hub = HubRecord(id: "h1", name: "Pi TV", host: "pitv.local")

private func tokens(paired: Bool = true) -> InMemoryTokenStore {
    let t = InMemoryTokenStore()
    if paired { try? t.saveToken("tkn", hubId: hub.id) }
    return t
}

/// Greets the first connection after it opens, like the real hub does.
private func greetWhenConnected(_ server: FakeHubServer) {
    Task {
        let end = ContinuousClock.now + .seconds(2)
        while ContinuousClock.now < end {
            if await server.connects >= 1 { await server.push(helloFrame); return }
            try? await Task.sleep(for: .milliseconds(5))
        }
    }
}

private func ackingServer(ok: Bool = true) async -> FakeHubServer {
    let s = FakeHubServer()
    await s.setOnSend { text in
        guard let obj = try? JSONSerialization.jsonObject(with: Data(text.utf8)) as? [String: Any], obj["t"] as? String == "cmd", let id = obj["id"] as? Int else { return [] }
        return ok
            ? [#"{"t":"ack","id":\#(id),"ok":true,"result":{}}"#]
            : [#"{"t":"ack","id":\#(id),"ok":false,"error":{"code":"not_found","message":"Nothing is playing"}}"#]
    }
    return s
}

@Test func oneShotSendsTheCommandAndReturnsTheAck() async throws {
    let server = await ackingServer()
    greetWhenConnected(server)
    let shot = OneShot(tokens: tokens(), transport: { _ in FakeTransport(server: server) }, timeout: .seconds(2))
    let ack = try await shot.send("playback", .object(["op": "toggle"]), to: hub)
    #expect(ack.ok)
    let sent = await server.sent
    #expect(sent.contains { $0.contains(#""cmd":"playback""#) && $0.contains(#""op":"toggle""#) })
}

@Test func oneShotNeedsAToken() async {
    let shot = OneShot(tokens: tokens(paired: false), transport: { _ in FakeTransport(server: FakeHubServer()) }, timeout: .milliseconds(200))
    await #expect(throws: OneShotError.notPaired) { try await shot.send("nav", .object(["to": "home"]), to: hub) }
}

@Test func oneShotGivesUpWhenTheHubNeverGreets() async {
    let shot = OneShot(tokens: tokens(), transport: { _ in FakeTransport(server: FakeHubServer()) }, timeout: .milliseconds(250))
    await #expect(throws: OneShotError.unreachable) { try await shot.send("nav", .object(["to": "home"]), to: hub) }
}

@Test func oneShotSurfacesHubErrors() async {
    let server = await ackingServer(ok: false)
    greetWhenConnected(server)
    let shot = OneShot(tokens: tokens(), transport: { _ in FakeTransport(server: server) }, timeout: .seconds(2))
    await #expect(throws: OneShotError.hub("Nothing is playing")) { try await shot.send("playback", .object(["op": "pause"]), to: hub) }
}

@Test func oneShotMessagesAreSpeakable() {
    #expect(OneShotError.unreachable.message.contains("Wi-Fi"))
    #expect(OneShotError.notPaired.message.contains("Pair"))
}
