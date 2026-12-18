import Foundation
import Testing
@testable import PiTVKit

private func hubState(status: String = "playing", paused: Bool = false, position: Double = 100) -> HubState {
    let json = """
    {"foreground":{"app":"mpv","app_id":"mpv"},
     "playback":{"status":"\(status)","item":{"id":"q","url":"https://www.youtube.com/watch?v=x","title":"Film"},"position":\(position),"duration":600,
                 "paused":\(paused),"speed":1.0,"live":false,"queue":[]},
     "volume":{"level":40,"muted":false},"tv":{"power":"on","active_source":true,"cec_available":true},
     "mirroring":{"airplay":{"enabled":false,"active":false},"android":{"active":false}},"apps_version":1,"actions_version":1}
    """
    return try! JSONDecoder().decode(HubState.self, from: Data(json.utf8))
}

private actor Sent {
    var items: [String] = []
    func add(_ s: String) { items.append(s) }
}

@Test func theFiveButtonsSendTheRightCommands() async {
    let sent = Sent()
    for c in LiveActivityCommand.allCases {
        _ = await LiveActivityRunner.run(c, send: { cmd, args in await sent.add("\(cmd) \(args)") }, readState: { hubState() })
    }
    let items = await sent.items
    #expect(items.count == 5)
    #expect(items[0].hasPrefix("playback") && items[0].contains("-10"))
    #expect(items[1].contains("toggle"))
    #expect(items[2].contains("10") && !items[2].contains("-10"))
    #expect(items[3].hasPrefix("volume") && items[3].contains("-5"))
    #expect(items[4].hasPrefix("volume") && items[4].contains("5") && !items[4].contains("-5"))
}

@Test func afterTheCommandTheCardShowsWhatTheHubSays() async {
    let at = Date(timeIntervalSince1970: 5)
    let r = await LiveActivityRunner.run(.playPause, send: { _, _ in }, readState: { hubState(status: "paused", paused: true, position: 250) }, now: { at })
    guard case .content(let c) = r else { Issue.record("expected content, got \(r)"); return }
    #expect(c.paused && c.elapsed == 250 && c.asOf == at && c.title == "Film" && c.source == "YouTube")
}

@Test func whenNothingPlaysAnyMoreTheCardEnds() async {
    let r = await LiveActivityRunner.run(.back, send: { _, _ in }, readState: { hubState(status: "idle") })
    #expect(r == .ended)
}

@Test func anUnreachableHubIsAMessageNotACrash() async {
    let a = await LiveActivityRunner.run(.forward, send: { _, _ in throw OneShotError.unreachable }, readState: { hubState() })
    #expect(a == .failed("Can't reach Pi TV"))
    let b = await LiveActivityRunner.run(.forward, send: { _, _ in struct Boom: Error {}; throw Boom() }, readState: { hubState() })
    #expect(b == .failed("Can't reach Pi TV"))
    let c = await LiveActivityRunner.run(.forward, send: { _, _ in throw OneShotError.hub("Nothing is playing") }, readState: { hubState() })
    #expect(c == .failed("Nothing is playing"))
    let d = await LiveActivityRunner.run(.forward, send: { _, _ in }, readState: { throw OneShotError.unreachable })
    #expect(d == .failed("Can't reach Pi TV"))
}
