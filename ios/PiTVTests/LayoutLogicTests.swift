import PiTVKit
import XCTest
@testable import PiTV

final class TVContextTests: XCTestCase {
    /// Models are decoded from JSON like the app receives them (their memberwise initialisers are not public).
    private func fg(_ app: String) -> Foreground {
        try! JSONDecoder().decode(Foreground.self, from: Data(#"{"app":"\#(app)","app_id":"x"}"#.utf8))
    }
    private func tile(_ id: String, _ title: String, kind: String) -> AppTile {
        try! JSONDecoder().decode(AppTile.self, from: Data(#"{"id":"\#(id)","title":"\#(title)","icon":"app","kind":"\#(kind)","running":false}"#.utf8))
    }
    private lazy var apps = [tile("youtube", "YouTube", kind: "command"), tile("web", "Web", kind: "browser")]

    func testCoreForegroundsMapToTheirLayouts() {
        XCTAssertEqual(TVContext.resolve(foreground: fg("launcher"), apps: apps), .launcher)
        XCTAssertEqual(TVContext.resolve(foreground: fg("mpv"), apps: apps), .player)
        XCTAssertEqual(TVContext.resolve(foreground: fg("desktop"), apps: apps), .browse)
        XCTAssertEqual(TVContext.resolve(foreground: fg("mirroring"), apps: apps), .launcher)
        XCTAssertEqual(TVContext.resolve(foreground: nil, apps: apps), .launcher)
    }

    func testBrowsersAndUnknownWindowsGetThePointer() {
        XCTAssertEqual(TVContext.resolve(foreground: fg("brave"), apps: []), .browse)
        XCTAssertEqual(TVContext.resolve(foreground: fg("Firefox"), apps: []), .browse)
        XCTAssertEqual(TVContext.resolve(foreground: fg("unknown"), apps: []), .browse)
        XCTAssertEqual(TVContext.resolve(foreground: fg("web"), apps: apps), .browse, "an apps.yaml entry of kind browser")
    }

    func testOtherAppsGetTheDpad() {
        XCTAssertEqual(TVContext.resolve(foreground: fg("youtube"), apps: apps), .app)
        XCTAssertEqual(TVContext.resolve(foreground: fg("something-new"), apps: apps), .app)
    }

    func testHeaderTitles() {
        XCTAssertEqual(TVContext.title(for: fg("youtube"), apps: apps), "YouTube")
        XCTAssertEqual(TVContext.title(for: fg("brave"), apps: apps), "Brave")
        XCTAssertEqual(TVContext.title(for: fg("mpv"), apps: apps), "Player")
    }

    func testCloseIsOfferedForWhatIsInFrontButNotTheHomeScreen() {
        XCTAssertEqual(TVContext.closableTitle(foreground: fg("brave"), apps: apps), "Brave")
        XCTAssertEqual(TVContext.closableTitle(foreground: fg("mpv"), apps: apps), "Player")
        XCTAssertNil(TVContext.closableTitle(foreground: fg("launcher"), apps: apps))
        let bare = try! JSONDecoder().decode(Foreground.self, from: Data(#"{"app":"desktop","app_id":""}"#.utf8))
        XCTAssertNil(TVContext.closableTitle(foreground: bare, apps: apps))
        XCTAssertNil(TVContext.closableTitle(foreground: nil, apps: apps))
    }
}

final class LiveTypingTests: XCTestCase {
    func testAppendingSendsOnlyTheNewText() {
        XCTAssertEqual(LiveTyping.edit(from: "hel", to: "hell"), .init(backspaces: 0, text: "l"))
        XCTAssertEqual(LiveTyping.edit(from: "", to: "hi"), .init(backspaces: 0, text: "hi"))
    }

    func testDeletingSendsBackspaces() {
        XCTAssertEqual(LiveTyping.edit(from: "hello", to: "hel"), .init(backspaces: 2, text: ""))
        XCTAssertEqual(LiveTyping.edit(from: "x", to: ""), .init(backspaces: 1, text: ""))
    }

    func testReplacingInTheMiddleRewritesFromTheFirstDifference() {
        // Autocorrect: "teh " -> "the "
        XCTAssertEqual(LiveTyping.edit(from: "teh ", to: "the "), .init(backspaces: 3, text: "he "))
    }

    func testUnchangedIsEmpty() {
        XCTAssertTrue(LiveTyping.edit(from: "same", to: "same").isEmpty)
    }

    func testPolishLettersAndEmojiCountAsOneBackspace() {
        XCTAssertEqual(LiveTyping.edit(from: "jaźń", to: "jaź"), .init(backspaces: 1, text: ""))
        XCTAssertEqual(LiveTyping.edit(from: "ok 😀", to: "ok "), .init(backspaces: 1, text: ""))
        XCTAssertEqual(LiveTyping.edit(from: "ok ", to: "ok 👨‍👩‍👧"), .init(backspaces: 0, text: "👨‍👩‍👧"))
    }

    func testLongTextIsChunkedUnderTheHubLimit() {
        let text = String(repeating: "ż", count: 1200)
        let parts = LiveTyping.chunks(text)
        XCTAssertEqual(parts.map(\.count), [500, 500, 200])
        XCTAssertTrue(parts.allSatisfy { $0.utf8.count <= 4096 })
        XCTAssertEqual(parts.joined(), text)
    }
}

final class TrackpadMathTests: XCTestCase {
    func testSlowMovementIsNotAmplifiedMuchAndFastIsAmplifiedMore() {
        let slow = TrackpadMath.pointerDelta(dx: 1, dy: 0, sensitivity: 1)
        let fast = TrackpadMath.pointerDelta(dx: 40, dy: 0, sensitivity: 1)
        XCTAssertEqual(slow.dx, 1.05, accuracy: 0.01)
        XCTAssertEqual(fast.dx / 40, 3, accuracy: 0.01, "gain is capped at 3x")
        XCTAssertEqual(TrackpadMath.pointerDelta(dx: 10, dy: 0, sensitivity: 2).dx, 2 * TrackpadMath.pointerDelta(dx: 10, dy: 0, sensitivity: 1).dx, accuracy: 0.001)
    }

    func testNaturalScrollFollowsTheFingers() {
        // Fingers move up (negative y) -> content moves up (positive dy).
        XCTAssertGreaterThan(TrackpadMath.scrollNotches(translation: -48, natural: true, speed: 1), 0)
        XCTAssertLessThan(TrackpadMath.scrollNotches(translation: -48, natural: false, speed: 1), 0)
        XCTAssertEqual(TrackpadMath.scrollNotches(translation: -48, natural: true, speed: 1), 2, accuracy: 0.001)
        XCTAssertEqual(TrackpadMath.scrollNotches(translation: -48, natural: true, speed: 2), 4, accuracy: 0.001)
    }
}
