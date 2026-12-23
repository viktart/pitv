import XCTest

/// E13-S11: a video in a web page. `tools/test-ui.sh` runs this in a second pass, with `tools/fake-page-video.py` playing the
/// part of the browser extension against the fake hub.
@MainActor
final class PageVideoUITests: XCTestCase {
    private func element(_ app: XCUIApplication, _ id: String) -> XCUIElement {
        app.descendants(matching: .any).matching(identifier: id).firstMatch
    }

    private func launch(layout: String) throws -> XCUIApplication {
        let env = ProcessInfo.processInfo.environment
        guard env["PITV_UI_PAGE"] == "1", let host = env["PITV_UI_HOST"], let token = env["PITV_UI_TOKEN"] else {
            throw XCTSkip("needs tools/test-ui.sh, second pass")
        }
        let app = XCUIApplication()
        app.launchArguments = ["-uitest-host", host, "-uitest-token", token, "-uitest-layout", layout]
        app.launch()
        return app
    }

    /// Owner feedback 2026-12-23: the keyboard opened from the browser layout could not be closed.
    func testAdaptiveBrowserLayoutCanCloseItsKeyboard() throws {
        let app = try launch(layout: "b")
        let field = element(app, "live-typing-field")
        XCTAssertTrue(field.waitForExistence(timeout: 20), app.debugDescription)
        XCTAssertTrue(element(app, "pointer-scroll-up").exists && element(app, "pointer-scroll-down").exists)
        XCTAssertTrue(element(app, "close-app").exists, "the browser can be closed from its layout")
        field.tap()
        let hide = element(app, "hide-keyboard")
        XCTAssertTrue(hide.waitForExistence(timeout: 5))
        hide.tap()
        let gone = XCTNSPredicateExpectation(predicate: NSPredicate(format: "exists == false"), object: hide)
        XCTAssertEqual(XCTWaiter().wait(for: [gone], timeout: 5), .completed, app.debugDescription)
        XCTAssertFalse(app.keyboards.firstMatch.exists)
    }

    /// Season and episode menus, volume in the player, and subtitle settings (owner feedback 2026-12-23).
    func testPlayerHasSeriesMenusVolumeAndSubtitleSettings() throws {
        let app = try launch(layout: "a")
        let mini = element(app, "mini-player")
        XCTAssertTrue(mini.waitForExistence(timeout: 20), app.debugDescription)
        mini.tap()
        XCTAssertTrue(element(app, "track-menu-season").waitForExistence(timeout: 5), app.debugDescription)
        XCTAssertTrue(element(app, "track-menu-episode").exists)
        XCTAssertTrue(app.sliders["volume-slider"].exists)
        // The volume bar is pinned over the bottom of the sheet: scroll the rows clear of it before tapping them.
        app.swipeUp()
        app.buttons["Subtitle settings"].firstMatch.tap()
        app.swipeUp()
        let bigger = element(app, "subtitle-size-up")
        XCTAssertTrue(bigger.waitForExistence(timeout: 5), app.debugDescription)
        bigger.tap()
        let value = element(app, "subtitle-size-value")
        let grown = XCTNSPredicateExpectation(predicate: NSPredicate(format: "label == '125 %'"), object: value)
        XCTAssertEqual(XCTWaiter().wait(for: [grown], timeout: 10), .completed, app.debugDescription)
        add(XCTAttachment(screenshot: app.screenshot()).keptForever("player-subtitle-settings"))
        element(app, "subtitle-reset").tap()
    }

    func testPageVideoHasSubtitleAudioAndQualityMenus() throws {
        let app = try launch(layout: "a")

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

private extension XCTAttachment {
    func keptForever(_ name: String) -> XCTAttachment {
        self.name = name
        lifetime = .keepAlways
        return self
    }
}
