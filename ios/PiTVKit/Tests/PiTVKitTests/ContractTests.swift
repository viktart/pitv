#if os(macOS)
import Foundation
import Testing
@testable import PiTVKit

/// Runs against a live fake hub started by `tools/test-mobile-contract.sh` (env PITV_CONTRACT_HOST, PITV_PAIRING_CMD).
private let host = ProcessInfo.processInfo.environment["PITV_CONTRACT_HOST"]

private func pairingCode(from command: String) throws -> String {
    let p = Process()
    p.executableURL = URL(fileURLWithPath: "/bin/bash")
    p.arguments = ["-c", command]
    let out = Pipe()
    p.standardOutput = out
    try p.run(); p.waitUntilExit()
    let text = String(decoding: out.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
    guard let r = text.range(of: #"code (\d{6})"#, options: .regularExpression) else { throw HubClientError.hub(.init(code: "no_code", message: text, details: nil)) }
    return String(text[r].suffix(6))
}

@Test(.enabled(if: host != nil)) func pairConnectPlayAndReceivePlaybackEvent() async throws {
    let host = try #require(host)
    let http = HubHTTP(base: URL(string: "http://\(host)")!)
    let info = try await http.info()
    #expect(Compatibility.check(info) == .ok)

    let start = try await http.pairStart(PairStartRequest(deviceName: "Contract test", platform: "ios"))
    let code = try pairingCode(from: try #require(ProcessInfo.processInfo.environment["PITV_PAIRING_CMD"]))
    let paired = try await http.pairConfirm(PairConfirmRequest(pairingId: start.pairingId, code: code))

    let token = try paired.requireToken()
    let client = HubClient(url: URL(string: "ws://\(host)/api/v1/ws")!, token: token)
    let events = await client.events()
    await client.start()
    for _ in 0..<100 { if await client.state == .connected { break }; try await Task.sleep(for: .milliseconds(50)) }
    #expect(await client.state == .connected)

    let authed = HubHTTP(base: URL(string: "http://\(host)")!, token: token)
    let resp = try await authed.play(PlayRequest(url: "https://youtu.be/dQw4w9WgXcQ", mode: .now, source: "contract"))
    #expect(resp.result == "starting")

    var sawPlayback = false
    let deadline = ContinuousClock.now + .seconds(5)
    for await e in events {
        if case .playback(let pb) = e, pb.item != nil { sawPlayback = true; break }
        if ContinuousClock.now > deadline { break }
    }
    #expect(sawPlayback)
    await client.stop()
}
#endif

private let tlsHost = ProcessInfo.processInfo.environment["PITV_TLS_HOST"]

@Test(.enabled(if: tlsHost != nil)) func tlsProbePinsTheHubAndRejectsAWrongFingerprint() async throws {
    let parts = try #require(tlsHost).split(separator: ":")
    let host = String(parts[0]), port = Int(parts[1])!
    let probe = try await TLSProbe.probe(host: host, port: port)
    #expect(probe.info.tls && probe.info.tlsFingerprint == probe.presentedFingerprint)
    // pinned fetch with the right fingerprint works...
    let good = HubHTTP(base: URL(string: "https://\(host):\(port)")!, fetch: HubHTTP.pinned(probe.presentedFingerprint))
    #expect(try await good.info().tls)
    // ...and a wrong fingerprint is a hard failure
    let bad = HubHTTP(base: URL(string: "https://\(host):\(port)")!, fetch: HubHTTP.pinned(String(repeating: "00:", count: 31) + "00"))
    await #expect(throws: (any Error).self) { _ = try await bad.info() }
}
