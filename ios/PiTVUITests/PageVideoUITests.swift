import XCTest

/// E13-S11: a video in a web page. `tools/test-ui.sh` runs this in a second pass, with `tools/fake-page-video.py` playing the
/// part of the browser extension against the fake hub.
@MainActor
final class PageVideoUITests: XCTestCase {
    private func element(_ app: XCUIApplication, _ id: String) -> XCUIElement {
        app.descendants(matching: .any).matching(identifier: id).firstMatch
    }

    func testPageVideoHasSubtitleAudioAndQualityMenus() throws {
        let env = ProcessInfo.processInfo.environment
        guard env["PITV_UI_PAGE"] == "1", let host = env["PITV_UI_HOST"], let token = env["PITV_UI_TOKEN"] else {
            throw XCTSkip("needs tools/test-ui.sh, second pass")
        }
        let app = XCUIApplication()
        app.launchArguments = ["-uitest-host", host, "-uitest-token", token, "-uitest-layout", "a"]
        app.launch()

        let mini = element(app, "mini-player")
        XCTAssertTrue(mini.waitForExistence(timeout: 20), "the page video should be now playing\n\(app.debugDescription)")
        mini.tap()
        XCTAssertTrue(element(app, "in-browser").waitForExistence(timeout: 5))
        XCTAssertTrue(element(app, "fill-screen").exists)

        let subtitles = element(app, "track-menu-subtitles")
        XCTAssertTrue(subtitles.waitForExistence(timeout: 5))
        subtitles.tap()
        let labels = ["Off", "English SDH", "English full", "Polski pełne", "Deutsch", "Français"]
        for label in labels { XCTAssertTrue(app.buttons[label].waitForExistence(timeout: 5), label) }
        XCTAssertTrue(app.buttons["English full"].isSelected)
        app.buttons["Polski pełne"].tap()

        // the checkmark moves with the hub's next event
        open(subtitles, app)
        let chosen = app.buttons["Polski pełne"]
        let selected = XCTNSPredicateExpectation(predicate: NSPredicate(format: "isSelected == true"), object: chosen)
        XCTAssertEqual(XCTWaiter().wait(for: [selected], timeout: 10), .completed)
        app.buttons["Off"].tap()

        open(element(app, "track-menu-quality"), app)
        for label in ["480p", "720p", "1080p"] { XCTAssertTrue(app.buttons[label].waitForExistence(timeout: 5), label) }
        XCTAssertTrue(app.buttons["720p"].isSelected)
    }

    /// A menu can be tapped only once the previous one has finished closing.
    private func open(_ menu: XCUIElement, _ app: XCUIApplication) {
        let hittable = XCTNSPredicateExpectation(predicate: NSPredicate(format: "isHittable == true"), object: menu)
        XCTAssertEqual(XCTWaiter().wait(for: [hittable], timeout: 5), .completed, app.debugDescription)
        menu.tap()
    }
}
