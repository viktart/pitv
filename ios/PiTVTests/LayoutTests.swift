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
