import Foundation
import Testing
@testable import PiTVKit

/// Decodes every shared fixture straight from the repo's `protocol/fixtures/` folder and re-encodes it.
private let fixturesDir: URL = {
    var url = URL(fileURLWithPath: #filePath)
    for _ in 0..<5 { url.deleteLastPathComponent() } // Tests/PiTVKitTests -> PiTVKit -> ios -> repo
    return url.appendingPathComponent("protocol/fixtures")
}()

private struct Index: Decodable {
    struct Entry: Decodable { var kind: String; var lenient: Bool? }
    var fixtures: [String: Entry]
}

private func load(_ name: String) throws -> Data { try Data(contentsOf: fixturesDir.appendingPathComponent(name)) }

/// Drops `null`s so that null and absent compare equal, as the contract says.
private func normalized(_ any: Any) -> NSObject {
    if let d = any as? [String: Any] {
        let out = NSMutableDictionary()
        for (k, v) in d where !(v is NSNull) { out[k] = normalized(v) }
        return out
    }
    if let a = any as? [Any] {
        let out = NSMutableArray()
        for v in a { out.add(normalized(v)) }
        return out
    }
    return any as? NSObject ?? NSNull()
}

private func roundTrip<T: Codable>(_ type: T.Type, _ data: Data, lenient: Bool, file: String) throws {
    let value = try JSONDecoder().decode(T.self, from: data)
    if lenient { return }
    let encoded = try JSONEncoder().encode(value)
    let a = normalized(try JSONSerialization.jsonObject(with: data, options: [.fragmentsAllowed]))
    let b = normalized(try JSONSerialization.jsonObject(with: encoded, options: [.fragmentsAllowed]))
    let same = a.isEqual(b)
    #expect(same, "round trip differs for \(file)")
}

@Test func nativePairingNeedsATokenButCookiePairingHasNone() throws {
    let native = try JSONDecoder().decode(PairConfirmResponse.self, from: load("pair_confirm_response.json"))
    #expect(try native.requireToken() == native.token)
    let cookie = try JSONDecoder().decode(PairConfirmResponse.self, from: load("pair_confirm_cookie_response.json"))
    #expect(cookie.token == nil)
    #expect(throws: PairingError.missingToken) { try cookie.requireToken() }
    let empty = PairConfirmResponse(deviceId: "d", token: "", hub: cookie.hub)
    #expect(throws: PairingError.missingToken) { try empty.requireToken() }
}

@Test func nativePairRequestsNeverAskForACookie() throws {
    let native = PairConfirmRequest(pairingId: "p_1", code: "123456")
    let json = try JSONSerialization.jsonObject(with: JSONEncoder().encode(native)) as? [String: Any]
    #expect(json?["session"] == nil)
    let web = try JSONDecoder().decode(PairConfirmRequest.self, from: load("pair_confirm_cookie_request.json"))
    #expect(web.session == "cookie")
    let start = try JSONDecoder().decode(PairStartRequest.self, from: load("pair_start_web.json"))
    #expect(start.platform == "web")
}

@Test func everyFixtureDecodesAndRoundTrips() throws {
    let index = try JSONDecoder().decode(Index.self, from: load("index.json"))
    #expect(index.fixtures.count >= 40)
    for (file, entry) in index.fixtures.sorted(by: { $0.key < $1.key }) {
        let data = try load(file)
        let lenient = entry.lenient ?? false
        switch entry.kind {
        case "http.info": try roundTrip(HubInfo.self, data, lenient: lenient, file: file)
        case "http.pair_start.request": try roundTrip(PairStartRequest.self, data, lenient: lenient, file: file)
        case "http.pair_start.response": try roundTrip(PairStartResponse.self, data, lenient: lenient, file: file)
        case "http.pair_confirm.request": try roundTrip(PairConfirmRequest.self, data, lenient: lenient, file: file)
        case "http.pair_confirm.response": try roundTrip(PairConfirmResponse.self, data, lenient: lenient, file: file)
        case "http.play.request": try roundTrip(PlayRequest.self, data, lenient: lenient, file: file)
        case "http.play.response": try roundTrip(PlayResponse.self, data, lenient: lenient, file: file)
        case "http.play_options": try roundTrip(PlayOptions.self, data, lenient: lenient, file: file)
        case "http.apps.response": try roundTrip(AppsResponse.self, data, lenient: lenient, file: file)
        case "http.actions.response": try roundTrip(ActionsResponse.self, data, lenient: lenient, file: file)
        case "http.devices.response": try roundTrip(DevicesResponse.self, data, lenient: lenient, file: file)
        case "http.bluetooth": try roundTrip(BluetoothState.self, data, lenient: lenient, file: file)
        case "http.system_status": try roundTrip(SystemStatus.self, data, lenient: lenient, file: file)
        case "http.error": try roundTrip(ApiErrorEnvelope.self, data, lenient: lenient, file: file)
        case "ws.hello": try roundTrip(Hello.self, data, lenient: lenient, file: file)
        case "ws.ack": try roundTrip(Ack.self, data, lenient: lenient, file: file)
        case "ws.pong": try roundTrip(Pong.self, data, lenient: lenient, file: file)
        case "ws.client.ping", "ws.client.cmd", "ws.client.pointer": try roundTrip(ClientMessage.self, data, lenient: lenient, file: file)
        case "ws.evt":
            let msg = try JSONDecoder().decode(ServerMessage.self, from: data)
            guard case .event(let ev) = msg else { Issue.record("\(file) is not an event"); continue }
            if case .unknown = ev { Issue.record("\(file) decoded as unknown event") }
        default: Issue.record("no decoder for kind \(entry.kind) (\(file))")
        }
    }
}

@Test func serverMessageDispatchesByType() throws {
    #expect({ if case .hello = (try? JSONDecoder().decode(ServerMessage.self, from: load("hello.json"))) { true } else { false } }())
    #expect({ if case .ack(let a) = (try? JSONDecoder().decode(ServerMessage.self, from: load("ack_ok.json"))) { a.ok && a.id == 17 } else { false } }())
    #expect({ if case .pong = (try? JSONDecoder().decode(ServerMessage.self, from: load("pong.json"))) { true } else { false } }())
}

@Test func unknownFieldsAreIgnored() throws {
    let hello = try JSONDecoder().decode(Hello.self, from: load("hello_unknown_fields.json"))
    #expect(hello.session == "s_a1b2c3d4e5f6")
    #expect(hello.state.volume.level == 45)
}

@Test func unknownEventAndMessageTypesDoNotThrow() throws {
    let evt = Data(#"{"t":"evt","evt":"from_the_future","data":{"x":1}}"#.utf8)
    guard case .event(.unknown(let name, let data)) = try JSONDecoder().decode(ServerMessage.self, from: evt) else { Issue.record("expected unknown event"); return }
    #expect(name == "from_the_future")
    #expect(data["x"]?.intValue == 1)
    guard case .unknown(let t) = try JSONDecoder().decode(ServerMessage.self, from: Data(#"{"t":"new_thing"}"#.utf8)) else { Issue.record("expected unknown"); return }
    #expect(t == "new_thing")
}

@Test func eventPayloadsAreTyped() throws {
    guard case .event(.playback(let pb)) = try JSONDecoder().decode(ServerMessage.self, from: load("evt_playback_playing.json")) else { Issue.record("playback"); return }
    #expect(pb.status == "playing" && pb.speed == 1.25 && pb.queue.count == 1 && pb.item?.title == "Never Gonna Give You Up")
    guard case .event(.deviceRevoked(let id)) = try JSONDecoder().decode(ServerMessage.self, from: load("evt_device_revoked.json")) else { Issue.record("revoked"); return }
    #expect(id == "d_1a2b3c4d5e6f")
    guard case .event(.playback(let err)) = try JSONDecoder().decode(ServerMessage.self, from: load("evt_playback_error.json")) else { Issue.record("error"); return }
    #expect(err.error?.code == "extraction_failed")
}

@Test func clientMessagesEncodeToWireFormat() throws {
    let enc = JSONEncoder(); enc.outputFormatting = [.sortedKeys]
    #expect(String(decoding: try enc.encode(ClientMessage.move(dx: 3.5, dy: -1.25)), as: UTF8.self) == #"{"dx":3.5,"dy":-1.25,"t":"m"}"#)
    #expect(String(decoding: try enc.encode(ClientMessage.button(.left, .double)), as: UTF8.self) == #"{"a":"double","b":"left","t":"b"}"#)
    let cmd = ClientMessage.cmd(id: 3, name: "key", args: .object(["key": "up"]))
    #expect(String(decoding: try enc.encode(cmd), as: UTF8.self) == #"{"args":{"key":"up"},"cmd":"key","id":3,"t":"cmd"}"#)
}
