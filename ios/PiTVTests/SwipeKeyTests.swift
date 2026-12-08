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
