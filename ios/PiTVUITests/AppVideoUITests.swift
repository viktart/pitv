import XCTest

/// E13-S12: the video of the YouTube app in Now Playing. `tools/test-ui.sh` runs this in a third pass; the fake hub gives an
/// opened app a window and a media session.
@MainActor
final class AppVideoUITests: XCTestCase {
    private var env: [String: String] { ProcessInfo.processInfo.environment }

    private func element(_ app: XCUIApplication, _ id: String) -> XCUIElement {
        app.descendants(matching: .any).matching(identifier: id).firstMatch
    }

    private func launch(layout: String) throws -> XCUIApplication {
        guard env["PITV_UI_APP"] == "1", let host = env["PITV_UI_HOST"], let token = env["PITV_UI_TOKEN"] else {
            throw XCTSkip("needs tools/test-ui.sh, third pass")
        }
        let app = XCUIApplication()
        app.launchArguments = ["-uitest-host", host, "-uitest-token", token, "-uitest-layout", layout]
        app.launch()
        return app
    }

    private func post(_ path: String, _ body: [String: String]) async throws {
        var req = URLRequest(url: URL(string: "http://\(env["PITV_UI_HOST"] ?? "")/api/v1/\(path)")!)
        req.httpMethod = "POST"
        req.setValue("Bearer \(env["PITV_UI_TOKEN"] ?? "")", forHTTPHeaderField: "Authorization")
        req.setValue("application/json", forHTTPHeaderField: "content-type")
        req.httpBody = try JSONSerialization.data(withJSONObject: body)
        let (_, response) = try await URLSession.shared.data(for: req)
        XCTAssertEqual((response as? HTTPURLResponse)?.statusCode, 202, path)
    }

    private func openVideo() async throws {
        try await post("play", ["url": "https://www.youtube.com/watch?v=aqz-KE-bpKQ", "mode": "app"])
    }

    private func wait(_ element: XCUIElement, _ predicate: String, _ app: XCUIApplication, file: StaticString = #filePath, line: UInt = #line) {
        let expectation = XCTNSPredicateExpectation(predicate: NSPredicate(format: predicate), object: element)
        XCTAssertEqual(XCTWaiter().wait(for: [expectation], timeout: 10), .completed, app.debugDescription, file: file, line: line)
    }

    /// The YouTube app is opened without a video first, then a video starts: the D-pad stays where it was.
    func testEveryLayoutShowsTheStripAndKeepsTheDpadStill() async throws {
        for layout in ["a", "b", "c", "d"] {
            guard env["PITV_UI_APP"] == "1" else { throw XCTSkip("needs tools/test-ui.sh, third pass") }
            try await post("apps/youtube/close", [:])
            try await post("apps/youtube/launch", [:])
            let app = try launch(layout: layout)
            let ok = element(app, "dpad-ok")
            XCTAssertTrue(ok.waitForExistence(timeout: 20), "layout \(layout)\n\(app.debugDescription)")
            XCTAssertTrue(app.staticTexts["Controls for a video in YouTube show here."].waitForExistence(timeout: 10), "layout \(layout)")
            let before = ok.frame

            try await openVideo()
            let title = element(app, "app-strip-title")
            XCTAssertTrue(title.waitForExistence(timeout: 10), "layout \(layout)\n\(app.debugDescription)")
            for id in ["app-seek-back", "app-play", "app-seek-forward", "app-next", "app-subtitles", "app-slower", "app-faster"] {
                XCTAssertTrue(element(app, id).isHittable, "layout \(layout): \(id)")
            }
            XCTAssertEqual(ok.frame, before, "layout \(layout): the D-pad moved when the video started")
            let shot = XCTAttachment(screenshot: app.screenshot())
            shot.name = "app-strip-\(layout)"
            shot.lifetime = .keepAlways
            add(shot)
            app.terminate()
        }
    }

    func testTheStripAndTheFullPlayerControlTheVideo() async throws {
        guard env["PITV_UI_APP"] == "1" else { throw XCTSkip("needs tools/test-ui.sh, third pass") }
        try await openVideo()
        let app = try launch(layout: "a")
        let title = element(app, "app-strip-title")
        XCTAssertTrue(title.waitForExistence(timeout: 20), app.debugDescription)
        XCTAssertEqual(title.label, "Now playing: Big Buck Bunny")

        element(app, "app-next").tap()
        wait(title, "label == 'Now playing: Video 2'", app)
        let play = element(app, "app-play")
        play.tap()
        wait(play, "label == 'Play'", app)

        title.tap()
        XCTAssertTrue(element(app, "in-app").waitForExistence(timeout: 5), app.debugDescription)
        XCTAssertFalse(element(app, "up-next").exists, "no queue")
        XCTAssertFalse(app.buttons["Speed 1.5 times"].exists, "no speed value")
        XCTAssertFalse(element(app, "fill-screen").exists)
        let previous = element(app, "app-player-previous")
        XCTAssertTrue(previous.waitForExistence(timeout: 5))
        let shot = XCTAttachment(screenshot: app.screenshot())
        shot.name = "app-player"
        shot.lifetime = .keepAlways
        add(shot)
        previous.tap()
        XCTAssertTrue(app.staticTexts["Video 1"].waitForExistence(timeout: 10), app.debugDescription)
    }
}
