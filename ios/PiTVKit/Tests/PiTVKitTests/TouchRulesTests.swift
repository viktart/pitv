import Foundation
import Testing
@testable import PiTVKit

/// The same table runs in Kotlin (`:core`), the web client and the hub tests: `protocol/touch-surface-cases.json`.
nonisolated(unsafe) private let cases: [String: Any] = {
    var url = URL(fileURLWithPath: #filePath)
    for _ in 0..<5 { url.deleteLastPathComponent() }
    let data = try! Data(contentsOf: url.appendingPathComponent("protocol/touch-surface-cases.json"))
    return try! JSONSerialization.jsonObject(with: data) as! [String: Any]
}()

private func list(_ key: String) -> [[String: Any]] { cases[key] as! [[String: Any]] }
private func num(_ v: Any?) -> Double { (v as? NSNumber)?.doubleValue ?? 0 }

private func describe(_ a: TouchRules.Action) -> (String, Double, Double, String) {
    switch a {
    case .scrubBegin(let p): ("scrubBegin", p, 0, "")
    case .scrubMove(let p, let d): ("scrubMove", p, d, "")
    case .scrubEnd(let p): ("scrubEnd", p, 0, "")
    case .scrubCancel: ("scrubCancel", 0, 0, "")
    case .seek(let s): ("seek", s, 0, "")
    case .key(let k): ("key", 0, 0, k)
    }
}

private func matches(_ actions: [TouchRules.Action], _ expected: [[String: Any]], _ name: String) {
    #expect(actions.count == expected.count, "\(name): \(actions) vs \(expected)")
    for (a, e) in zip(actions, expected) {
        let (type, p, d, k) = describe(a)
        #expect(type == e["type"] as? String, "\(name)")
        switch type {
        case "scrubBegin", "scrubEnd": #expect(abs(p - num(e["position"])) < 0.01, "\(name)")
        case "scrubMove": #expect(abs(p - num(e["position"])) < 0.01 && abs(d - num(e["delta"])) < 0.01, "\(name)")
        case "seek": #expect(p == num(e["seconds"]), "\(name)")
        case "key": #expect(k == e["key"] as? String, "\(name)")
        default: break
        }
    }
}

@Test func zones() {
    for c in list("zone") {
        let z = TouchRules.zone(x: num(c["x"]), width: num(c["width"]))
        #expect("\(z)" == c["zone"] as? String, "x=\(num(c["x"]))")
    }
}

@Test func gainCurve() {
    for c in list("gain") { #expect(abs(TouchRules.gain(pointsPerSecond: num(c["v"]), duration: num(c["duration"])) - num(c["gain"])) < 0.0001) }
}

@Test func theSurfaceScrubsOnlyForSeekableVideoInMpv() {
    for c in list("scrubs") {
        let dur = c["duration"] as? NSNumber
        let p = PlaybackState(status: c["status"] as! String, item: nil, position: 0, duration: dur?.doubleValue, paused: false, speed: 1,
                              live: c["live"] as! Bool, queue: [], error: nil, resumeFrom: nil)
        #expect(TouchRules.scrubs(foregroundApp: c["app"] as? String, playback: p) == (c["scrubs"] as! Bool), "\(c)")
    }
    #expect(!TouchRules.scrubs(foregroundApp: "mpv", playback: nil))
}

@Test func gestures() {
    let d = cases["defaults"] as! [String: Any]
    for c in list("gestures") {
        let name = c["name"] as! String
        var g = TouchRules.Gesture(startX: num(c["startX"]), width: num(d["width"]), scrubbing: c["scrubbing"] as! Bool,
                                      position: num(d["position"]), duration: c["duration"].map(num) ?? num(d["duration"]))
        for u in c["updates"] as! [[String: Any]] {
            let out = g.update(tx: num(u["tx"]), ty: num(u["ty"]), t: num(u["t"]))
            matches(out, (u["emits"] as? [[String: Any]]) ?? [], name)
        }
        matches(g.end(t: num(c["endT"])), c["end"] as! [[String: Any]], name)
    }
}

@Test func edgeTapsAddUp() {
    for c in list("skips") {
        var acc = TouchRules.SkipAccumulator()
        let totals = (c["totals"] as! [NSNumber]).map(\.doubleValue)
        for (tap, want) in zip(c["taps"] as! [[String: Any]], totals) {
            #expect(acc.add(num(tap["s"]), at: num(tap["at"])) == want, "\(c["name"]!)")
        }
    }
    #expect(TouchRules.SkipAccumulator.label(30) == "+30")
    #expect(TouchRules.SkipAccumulator.label(-20) == "−20")
}

@Test func timeText() {
    for c in list("text") {
        if let s = c["seconds"] { #expect(TouchRules.clockText(num(s)) == c["clock"] as? String) }
        if let d = c["delta"] { #expect(TouchRules.deltaText(num(d)) == c["text"] as? String) }
    }
}
