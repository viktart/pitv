import Foundation
import Testing
@testable import PiTVKit

private func fixture(_ name: String) throws -> Data {
    var url = URL(fileURLWithPath: #filePath)
    for _ in 0..<5 { url.deleteLastPathComponent() } // Tests/PiTVKitTests -> PiTVKit -> ios -> repo
    return try Data(contentsOf: url.appendingPathComponent("protocol/fixtures").appendingPathComponent(name))
}

private func options(_ file: String) throws -> PlayOptions {
    try JSONDecoder().decode(PlayOptions.self, from: fixture(file))
}

@Test func theHubsOrderIsKeptAndTheAppComesFirstForYouTube() throws {
    let choices = ShareChoices.make(try options("play_options_youtube.json"))
    #expect(choices.map(\.label) == ["Open in YouTube", "Play now", "Add to queue", "Open in browser"])
    #expect(choices.first?.mode == .app && choices.first?.app == "youtube")
    #expect(choices.dropFirst().map(\.mode) == [.now, .queue, .browser])
}

@Test func anyOtherLinkGetsTheClassicThreeInTheOldOrder() throws {
    #expect(ShareChoices.make(try options("play_options_other.json")) == ShareChoices.classic)
    #expect(ShareChoices.classic.map(\.label) == ["Play now", "Add to queue", "Open in browser"])
}

@Test func noAnswerGivesTheClassicThree() {
    #expect(ShareChoices.make(nil) == ShareChoices.classic)
}

@Test func aModeThisAppDoesNotKnowIsSkipped() throws {
    let choices = ShareChoices.make(try options("play_options_unknown_mode.json"))
    #expect(choices.map(\.label) == ["Open in YouTube", "Play now", "Add to queue", "Open in browser"])
}

@Test func autoAnAppWithoutAnIdAndAnEmptyListAreHandled() {
    let odd = PlayOptions(normalizedUrl: "https://x", kind: "browser", options: [PlayOption(mode: "auto"), PlayOption(mode: "app")])
    #expect(ShareChoices.make(odd) == ShareChoices.classic, "nothing usable: the classic three")
    let titled = PlayOptions(normalizedUrl: "https://x", kind: "ytdlp", options: [PlayOption(mode: "app", app: "tube"), PlayOption(mode: "app", app: "b", title: "Brave")])
    #expect(ShareChoices.make(titled).map(\.label) == ["Open in tube", "Open in Brave"], "no title: the app id")
}

@Test func theAppModeSurvivesInTheStoredDefaultAndAnUnknownStoredModeFallsBackToAuto() {
    let prefs = PrefsStore(suite: "tv.pitv.tests.sharechoices")
    prefs.defaultShareMode = .app
    #expect(prefs.defaultShareMode == .app)
    UserDefaults(suiteName: "tv.pitv.tests.sharechoices")?.set("from-the-future", forKey: "shareMode")
    #expect(prefs.defaultShareMode == .auto)
    UserDefaults(suiteName: "tv.pitv.tests.sharechoices")?.removePersistentDomain(forName: "tv.pitv.tests.sharechoices")
}

private let hub = HubRecord(id: "h", name: "Pi TV", host: "pitv.local")

private func store() -> InMemoryTokenStore {
    let s = InMemoryTokenStore(); try? s.saveToken("tok", hubId: "h"); return s
}

private func response(_ code: Int, _ body: Data, _ req: URLRequest) -> (Data, HTTPURLResponse) {
    (body, HTTPURLResponse(url: req.url!, statusCode: code, httpVersion: nil, headerFields: nil)!)
}

@Test func asksTheHubForOptionsWithTheLinkFullyEscapedAndTheBearer() async throws {
    let seen = LockedBox<URLRequest?>(nil)
    let body = try fixture("play_options_youtube.json")
    let svc = ShareService(tokens: store()) { req in seen.value = req; return response(200, body, req) }
    let link = URL(string: "https://www.youtube.com/watch?v=abc&list=PL1&t=5")!
    let got = await svc.options(for: link, hub: hub)
    #expect(got?.options.first?.mode == "app")
    #expect(seen.value?.url?.path == "/api/v1/play/options")
    #expect(seen.value?.url?.absoluteString.hasSuffix("?url=https%3A%2F%2Fwww.youtube.com%2Fwatch%3Fv%3Dabc%26list%3DPL1%26t%3D5") == true)
    #expect(seen.value?.value(forHTTPHeaderField: "Authorization") == "Bearer tok")
    #expect(seen.value?.timeoutInterval == 0.7)
}

@Test func anOlderHubAnErrorAndANetworkFailureAllMeanNoOptions() async {
    let link = URL(string: "https://youtu.be/x")!
    let old = ShareService(tokens: store()) { req in response(404, Data(#"{"error":{"code":"not_found","message":"no"}}"#.utf8), req) }
    #expect(await old.options(for: link, hub: hub) == nil)
    let broken = ShareService(tokens: store()) { _ in throw URLError(.notConnectedToInternet) }
    #expect(await broken.options(for: link, hub: hub) == nil)
    let noToken = ShareService(tokens: InMemoryTokenStore()) { req in response(200, Data(), req) }
    #expect(await noToken.options(for: link, hub: hub) == nil)
}

@Test func aSlowHubIsNotWaitedFor() async throws {
    let body = try fixture("play_options_youtube.json")
    let svc = ShareService(tokens: store()) { req in
        try await Task.sleep(for: .seconds(5))
        return response(200, body, req)
    }
    let started = ContinuousClock.now
    let got = await svc.options(for: URL(string: "https://youtu.be/x")!, hub: hub, timeout: Duration.milliseconds(100))
    #expect(got == nil)
    #expect(ContinuousClock.now - started < .seconds(2))
}

@Test func sendingTheAppModeCarriesTheAppId() async {
    let seen = LockedBox<URLRequest?>(nil)
    let svc = ShareService(tokens: store()) { req in
        seen.value = req
        return response(202, Data(#"{"result":"opened_in_app","normalized_url":"https://www.youtube.com/watch?v=x","app":"youtube"}"#.utf8), req)
    }
    let out = await svc.send(url: URL(string: "https://youtu.be/x")!, mode: .app, app: "youtube", to: hub)
    guard case .sent(let r) = out else { Issue.record("expected sent"); return }
    #expect(r.result == "opened_in_app" && r.app == "youtube")
    let body = seen.value?.httpBody.flatMap { String(bytes: $0, encoding: .utf8) } ?? ""
    #expect(body.contains(#""mode":"app""#) && body.contains(#""app":"youtube""#))
}
