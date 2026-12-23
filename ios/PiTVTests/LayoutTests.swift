import PiTVKit
import XCTest
@testable import PiTV

@MainActor
final class LayoutTests: XCTestCase {
    private func defaults() -> UserDefaults {
        let d = UserDefaults(suiteName: "tv.pi.layouttests-\(UUID().uuidString)")!
        return d
    }

    func testArgumentsParseNamesAndLetters() {
        XCTAssertEqual(RemoteLayout(argument: "a"), .oneRemote)
        XCTAssertEqual(RemoteLayout(argument: "One-Remote"), .oneRemote)
        XCTAssertEqual(RemoteLayout(argument: "b"), .adaptive)
        XCTAssertEqual(RemoteLayout(argument: "Control Center"), .controlCenter)
        XCTAssertEqual(RemoteLayout(argument: "d"), .adaptiveCenter)
        XCTAssertEqual(RemoteLayout(argument: "Adaptive Center"), .adaptiveCenter)
        XCTAssertEqual(RemoteLayout(argument: "classic"), .classic)
        XCTAssertNil(RemoteLayout(argument: "zzz"))
    }

    func testLaunchOverrideReadsTheFlagAndIgnoresJunk() {
        XCTAssertEqual(RemoteLayout.launchOverride(arguments: ["app", "-uitest-layout", "c"]), .controlCenter)
        XCTAssertNil(RemoteLayout.launchOverride(arguments: ["app", "-uitest-layout"]))
        XCTAssertNil(RemoteLayout.launchOverride(arguments: ["app", "-uitest-layout", "nope"]))
        XCTAssertNil(RemoteLayout.launchOverride(arguments: ["app"]))
    }

    func testDefaultsToOneRemoteAndPersistsChanges() {
        let d = defaults()
        let store = LayoutStore(defaults: d)
        XCTAssertEqual(store.layout, .oneRemote)
        store.layout = .adaptive
        XCTAssertEqual(LayoutStore(defaults: d).layout, .adaptive)
    }

    func testLaunchOverrideIsNotSavedUntilTheUserChoosesOne() {
        let d = defaults()
        let store = LayoutStore(defaults: d, override: .controlCenter)
        XCTAssertEqual(store.layout, .controlCenter)
        XCTAssertNil(d.string(forKey: LayoutStore.key), "an override is for this launch only")
        store.layout = .classic
        XCTAssertEqual(d.string(forKey: LayoutStore.key), "classic")
    }

    func testChangeCallbackFiresOnlyOnRealChanges() {
        var seen: [RemoteLayout] = []
        let store = LayoutStore(defaults: defaults(), onChange: { seen.append($0) })
        store.layout = .oneRemote // already the default
        store.layout = .adaptive
        store.layout = .adaptive
        XCTAssertEqual(seen, [.adaptive])
    }
}

/// Adaptive center: what fills the middle, and which actions get a one-tap chip.
final class AdaptiveCenterTests: XCTestCase {
    func testTheMiddleFollowsTheTV() {
        XCTAssertEqual(MainSurface.pair(for: .launcher, hasMedia: false), .init(main: .dpad, other: .trackpad))
        XCTAssertEqual(MainSurface.pair(for: .app, hasMedia: false), .init(main: .dpad, other: .trackpad))
        XCTAssertEqual(MainSurface.pair(for: .browse, hasMedia: false), .init(main: .trackpad, other: .dpad))
        XCTAssertEqual(MainSurface.pair(for: .player, hasMedia: true), .init(main: .player, other: .dpad))
    }

    func testThePlayerOnlyShowsWhenThereIsSomethingInIt() {
        XCTAssertEqual(MainSurface.pair(for: .player, hasMedia: false), .init(main: .dpad, other: .trackpad))
        // Playing behind the launcher or in a web page: the mini player shows it, the controls stay.
        XCTAssertEqual(MainSurface.pair(for: .launcher, hasMedia: true).main, .dpad)
        XCTAssertEqual(MainSurface.pair(for: .browse, hasMedia: true).main, .trackpad)
    }

    func testActionsThatAskFirstGetNoChip() throws {
        let json = """
        [{"id":"update","title":"Update","icon":"sync","confirm":false,"output":"none"},
         {"id":"wipe","title":"Wipe","icon":"delete","confirm":true,"output":"none"},
         {"id":"sys.reboot","title":"Reboot","icon":"restart_alt","confirm":true,"output":"none"},
         {"id":"sys.airplay-toggle","title":"AirPlay","icon":"cast","confirm":false,"output":"none"}]
        """
        let actions = try JSONDecoder().decode([QuickAction].self, from: Data(json.utf8))
        XCTAssertEqual(QuickActionList.shortcuts(actions).map(\.id), ["update"])
        XCTAssertEqual(QuickActionList.visible(actions).map(\.id), ["update", "wipe"])
    }
}
