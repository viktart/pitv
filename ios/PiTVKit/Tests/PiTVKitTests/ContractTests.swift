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

/// A new paired device on the fake hub: pairs with the code the hub prints, returns an authorized HTTP client.
private func pairedHTTP(_ host: String, name: String) async throws -> HubHTTP {
    let http = HubHTTP(base: URL(string: "http://\(host)")!)
    let start = try await http.pairStart(PairStartRequest(deviceName: name, platform: "ios"))
    let code = try pairingCode(from: try #require(ProcessInfo.processInfo.environment["PITV_PAIRING_CMD"]))
    let paired = try await http.pairConfirm(PairConfirmRequest(pairingId: start.pairingId, code: code))
    return HubHTTP(base: URL(string: "http://\(host)")!, token: try paired.requireToken())
}

/// E13-S10: the hub offers "Open in YouTube" first for a YouTube link, and mode `app` opens it (the fake hub opens the app's window).
@Test(.enabled(if: host != nil)) func youtubeLinksOfferTheAppFirstAndOpenInIt() async throws {
    let host = try #require(host)
    let http = try await pairedHTTP(host, name: "Contract test (app)")

    let youtube = try await http.playOptions(for: "Look: https://youtu.be/dQw4w9WgXcQ?si=x&t=30")
    #expect(youtube.normalizedUrl == "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=30")
    #expect(ShareChoices.make(youtube).map(\.label) == ["Open in YouTube", "Play now", "Add to queue", "Open in browser"])
    let other = try await http.playOptions(for: "https://example.com/video.mp4")
    #expect(ShareChoices.make(other) == ShareChoices.classic)

    let opened = try await http.play(PlayRequest(url: "https://youtu.be/dQw4w9WgXcQ", mode: .app, source: "contract"))
    #expect(opened.result == "opened_in_app" && opened.app == "youtube")
    var foreground = ""
    for _ in 0..<40 {
        foreground = try await http.state().foreground.app
        if foreground == "youtube" { break }
        try await Task.sleep(for: .milliseconds(100))
    }
    #expect(foreground == "youtube")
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

/// E13-S11: with `tools/fake-page-video.py` as the browser extension, the page video is what plays, and a chosen subtitle comes
/// back selected.
@Test(.enabled(if: host != nil && ProcessInfo.processInfo.environment["PITV_CONTRACT_PAGE"] == "1"))
func aPageVideoIsNowPlayingAndSwitchesSubtitles() async throws {
    let host = try #require(host)
    let http = try await pairedHTTP(host, name: "Contract test (page)")
    var state = try await http.state().playback
    for _ in 0..<50 where !state.isPage {
        try await Task.sleep(for: .milliseconds(100))
        state = try await http.state().playback
    }
    #expect(state.isPage && state.page?.adapter == "venom")
    #expect(TrackMenus.make(state).map(\.kind) == [.subtitles, .audio, .quality])
    let polish = try #require(state.tracks?.subtitles?.first(where: { $0.lang == "pl" }))
    #expect(!polish.selected)

    let client = HubClient(url: URL(string: "ws://\(host)/api/v1/ws")!, token: try #require(http.token))
    await client.start()
    for _ in 0..<100 { if await client.state == .connected { break }; try await Task.sleep(for: .milliseconds(50)) }
    let ack = try await client.send("playback", .object(["op": "select_track", "value": .object(["kind": "subtitles", "id": .string(polish.id)])]))
    #expect(ack.ok)
    for _ in 0..<50 {
        state = try await http.state().playback
        if state.tracks?.subtitles?.first(where: \.selected)?.id == polish.id { break }
        try await Task.sleep(for: .milliseconds(100))
    }
    #expect(state.tracks?.subtitles?.filter(\.selected).map(\.id) == [polish.id])
    do {
        _ = try await client.send("playback", .object(["op": "select_track", "value": .object(["kind": "subtitles", "id": "9:none"])]))
        Issue.record("the hub accepted a track id the video does not have")
    } catch HubClientError.hub(let error) {
        #expect(error.code == "invalid_args")
    }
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
