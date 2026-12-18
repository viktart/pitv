import Foundation
import Testing
@testable import PiTVKit

nonisolated(unsafe) private let nowCases: [String: Any] = {
    var url = URL(fileURLWithPath: #filePath)
    for _ in 0..<5 { url.deleteLastPathComponent() }
    return try! JSONSerialization.jsonObject(with: Data(contentsOf: url.appendingPathComponent("protocol/now-playing-cases.json"))) as! [String: Any]
}()

private func dbl(_ v: Any?) -> Double? { (v as? NSNumber)?.doubleValue }

private func playback(_ p: [String: Any]) -> PlaybackState {
    let url = p["url"] as? String
    let item = url.map { PlaybackItem(id: "q1", url: $0, title: p["title"] as? String, thumbnail: nil, source: nil) }
    return PlaybackState(status: p["status"] as! String, item: item, position: dbl(p["position"]), duration: dbl(p["duration"]), paused: p["paused"] as! Bool,
                         speed: dbl(p["speed"])!, live: p["live"] as! Bool, queue: [], error: nil, resumeFrom: nil)
}

@Test func lockScreenContentFollowsTheSharedTable() {
    let at = Date(timeIntervalSince1970: 1_000_000)
    for c in nowCases["cases"] as! [[String: Any]] {
        let name = c["name"] as! String
        let got = LiveActivityContent.make(playback(c["playback"] as! [String: Any]), asOf: at)
        guard let e = c["expect"] as? [String: Any] else { #expect(got == nil, "\(name)"); continue }
        guard let got else { Issue.record("\(name): no card"); continue }
        #expect(got.title == e["title"] as? String, "\(name)")
        #expect(got.source == e["source"] as? String, "\(name)")
        #expect(got.live == e["live"] as? Bool, "\(name)")
        #expect(got.paused == e["paused"] as? Bool, "\(name)")
        #expect(got.elapsed == dbl(e["elapsed"]), "\(name)")
        #expect(got.duration == dbl(e["duration"]), "\(name)")
        #expect(got.speed == dbl(e["speed"]), "\(name)")
    }
}

private func content(elapsed: Double, duration: Double, speed: Double = 1, paused: Bool = false) -> LiveActivityContent {
    LiveActivityContent(title: "t", source: "s", live: false, paused: paused, speed: speed, elapsed: elapsed, duration: duration,
                        asOf: Date(timeIntervalSince1970: 1_000_000))
}

@Test func theProgressTimerIsPlacedSoTheCardIsRightWithoutUpdates() throws {
    let c = content(elapsed: 100, duration: 1000)
    let r = try #require(c.timerRange)
    #expect(r.lowerBound == c.asOf.addingTimeInterval(-100) && r.upperBound == c.asOf.addingTimeInterval(900))
}

@Test func atOneAndAHalfTimesTheIntervalIsScaledAndTheCardShowsAnEndTime() throws {
    let c = content(elapsed: 150, duration: 300, speed: 1.5)
    let r = try #require(c.timerRange)
    #expect(r.lowerBound == c.asOf.addingTimeInterval(-100) && r.upperBound == c.asOf.addingTimeInterval(100), "300 s of video take 200 s at 1.5x")
    #expect(c.showsEndTime && c.predictedEnd == c.asOf.addingTimeInterval(100))
    #expect(!content(elapsed: 1, duration: 10).showsEndTime)
}

@Test func pausedShowsAFixedProgressAndNoEndTime() {
    let c = content(elapsed: 250, duration: 1000, paused: true)
    #expect(c.pausedProgress == 0.25 && c.predictedEnd == nil && !c.showsEndTime)
}

@Test func theCardGoesStaleFiveMinutesAfterTheLastStateOrJustAfterTheEnd() {
    let long = content(elapsed: 0, duration: 7200)
    #expect(long.staleDate == long.asOf.addingTimeInterval(300), "an hour-long video: the five-minute cap")
    #expect(!long.isStale(at: long.asOf.addingTimeInterval(299)) && long.isStale(at: long.asOf.addingTimeInterval(300)))
    let short = content(elapsed: 50, duration: 60)
    #expect(short.staleDate == short.asOf.addingTimeInterval(10 + 30), "the video ends in 10 s: 30 s grace after that")
    let paused = content(elapsed: 50, duration: 60, paused: true)
    #expect(paused.staleDate == paused.asOf.addingTimeInterval(300), "a paused video does not end by itself")
}

@Test func aLiveStreamHasNoProgress() {
    let c = LiveActivityContent(title: "t", source: "s", live: true, paused: false, speed: 1, elapsed: nil, duration: nil, asOf: .now)
    #expect(c.timerRange == nil && c.pausedProgress == nil && c.predictedEnd == nil)
}

@Test func theCardIsOnlyUpdatedForRealChanges() {
    let old = content(elapsed: 100, duration: 1000)
    var tick = old; tick.elapsed = 101; tick.asOf = old.asOf.addingTimeInterval(1)
    #expect(!tick.needsUpdate(over: old), "the position moving along as predicted is not a change")
    var jump = old; jump.elapsed = 400; jump.asOf = old.asOf.addingTimeInterval(1)
    #expect(jump.needsUpdate(over: old), "a seek is")
    var paused = old; paused.paused = true
    #expect(paused.needsUpdate(over: old))
    var next = old; next.title = "Next"
    #expect(next.needsUpdate(over: old))
    var fast = old; fast.speed = 1.5
    #expect(fast.needsUpdate(over: old))
}

@Test func theContentStateFromAnApplePushDecodes() throws {
    // exactly what the hub's push planner sends (`push_logic.content_state`)
    let json = #"{"content":{"title":"Film","source":"YouTube","live":false,"paused":true,"speed":1.5,"elapsed":12.5,"duration":600.0,"as_of":1000000.0},"message":null}"#
    struct State: Codable, Equatable { var content: LiveActivityContent; var message: String? }
    let state = try JSONDecoder().decode(State.self, from: Data(json.utf8))
    #expect(state.content.title == "Film" && state.content.paused && state.content.speed == 1.5 && state.content.elapsed == 12.5)
    #expect(state.content.asOf == Date(timeIntervalSince1970: 1_000_000) && state.message == nil)
    let again = try JSONDecoder().decode(State.self, from: JSONEncoder().encode(state))
    #expect(again == state)
}
