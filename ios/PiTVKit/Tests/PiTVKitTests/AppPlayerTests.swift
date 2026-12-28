import Foundation
import Testing
@testable import PiTVKit

/// The YouTube app's video (E13-S12).
private func playback(_ name: String) throws -> PlaybackState {
    var url = URL(fileURLWithPath: #filePath)
    for _ in 0..<5 { url.deleteLastPathComponent() }
    let data = try Data(contentsOf: url.appendingPathComponent("protocol/fixtures/\(name)"))
    struct Event: Decodable { var data: PlaybackState }
    return try JSONDecoder().decode(Event.self, from: data).data
}

@Test func theAppsVideoSaysWhichControlsWork() throws {
    let full = try playback("evt_playback_app.json")
    #expect(full.isApp && !full.isPage)
    #expect(full.appPlayer?.app == "youtube" && full.appPlayer?.artist == "A Channel")
    #expect(full.appPlayer?.offers("speed_step") == true)
    let minimal = try playback("evt_playback_app_minimal.json")
    #expect(minimal.appPlayer?.controls == [] && minimal.duration == nil && minimal.item?.thumbnail == nil)
    let unknown = try playback("evt_playback_app_unknown_control.json")
    #expect(unknown.appPlayer?.offers("subtitles") == true && unknown.appPlayer?.offers("next") == false)
}

@Test func theLockScreenCardNamesTheApp() throws {
    let card = try #require(LiveActivityContent.make(try playback("evt_playback_app.json"), asOf: Date()))
    #expect(card.source == "YouTube" && card.title == "A Video" && card.duration == 1800)
}

@Test func theTokenGoesOnlyToTheHubsArtwork() async throws {
    let seen = Box()
    let http = HubHTTP(base: URL(string: "http://pitv.local:8765")!, token: "t0k") { req in
        await seen.add(req)
        return (Data([1, 2]), HTTPURLResponse(url: req.url!, statusCode: 200, httpVersion: nil, headerFields: nil)!)
    }
    #expect(try await http.picture("/api/v1/artwork/abc") == Data([1, 2]))
    for bad in ["https://i.example.com/a.jpg", "/api/v1/state", "//evil.example.com/x"] {
        await #expect(throws: URLError.self) { try await http.picture(bad) }
    }
    let requests = await seen.all
    #expect(requests.map { $0.url?.absoluteString } == ["http://pitv.local:8765/api/v1/artwork/abc"])
    #expect(requests.first?.value(forHTTPHeaderField: "Authorization") == "Bearer t0k")
}

private actor Box {
    var all: [URLRequest] = []
    func add(_ r: URLRequest) { all.append(r) }
}
