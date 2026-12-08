import XCTest
@testable import PiTV

final class SwipeKeyTests: XCTestCase {
    func testDominantAxisAndTap() {
        XCTAssertEqual(SwipeKey.key(dx: 80, dy: 10), "right")
        XCTAssertEqual(SwipeKey.key(dx: -80, dy: 10), "left")
        XCTAssertEqual(SwipeKey.key(dx: 5, dy: 90), "down")
        XCTAssertEqual(SwipeKey.key(dx: 5, dy: -90), "up")
        XCTAssertEqual(SwipeKey.key(dx: 3, dy: -4), "ok")
    }
}

final class InterpolationTests: XCTestCase {
    private let t0 = Date(timeIntervalSince1970: 1000)

    func testAdvancesWhilePlayingAtSpeed() {
        let p = Interpolation.position(reported: 10, stamp: t0, now: t0.addingTimeInterval(2), speed: 1.5, playing: true, duration: 100)
        XCTAssertEqual(p, 13, accuracy: 0.001)
    }

    func testHoldsWhenPausedAndClampsToDuration() {
        XCTAssertEqual(Interpolation.position(reported: 10, stamp: t0, now: t0.addingTimeInterval(5), speed: 1, playing: false, duration: 100), 10)
        XCTAssertEqual(Interpolation.position(reported: 99, stamp: t0, now: t0.addingTimeInterval(5), speed: 1, playing: true, duration: 100), 100)
    }
}
