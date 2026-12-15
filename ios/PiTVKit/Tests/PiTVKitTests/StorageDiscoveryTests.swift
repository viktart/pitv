import Foundation
import Testing
@testable import PiTVKit

@Test func keychainRoundTripAndDelete() throws {
    let store = KeychainTokenStore(service: "tv.pi.hub-token.tests-\(UUID().uuidString)")
    #expect(store.token(hubId: "h1") == nil)
    try store.saveToken("secret-1", hubId: "h1")
    #expect(store.token(hubId: "h1") == "secret-1")
    try store.saveToken("secret-2", hubId: "h1") // overwrite
    #expect(store.token(hubId: "h1") == "secret-2")
    store.deleteToken(hubId: "h1")
    #expect(store.token(hubId: "h1") == nil)
}

@Test func prefsStoreKeepsHubsAndLastHub() {
    let prefs = PrefsStore(suite: "tv.pi.tests-\(UUID().uuidString)")
    #expect(prefs.hubs.isEmpty && prefs.defaultShareMode == .auto)
    prefs.upsert(HubRecord(id: "a", name: "Pi TV", host: "192.168.1.5"))
    prefs.upsert(HubRecord(id: "a", name: "Living room", host: "192.168.1.6"))
    prefs.upsert(HubRecord(id: "b", name: "Bedroom", host: "pitv2.local", port: 9000))
    prefs.lastHubId = "a"
    prefs.defaultShareMode = .queue
    #expect(prefs.hubs.map(\.name) == ["Living room", "Bedroom"])
    #expect(prefs.hubs[1].wsURL.absoluteString == "ws://pitv2.local:9000/api/v1/ws")
    prefs.remove(hubId: "a")
    #expect(prefs.lastHubId == nil && prefs.hubs.count == 1 && prefs.defaultShareMode == .queue)
}

@Test func dedupeByTxtIdKeepsFirstAndOrder() {
    let list = [DiscoveredHub(id: "x", name: "Pi TV", host: "192.168.1.5", port: 8765), DiscoveredHub(id: "y", name: "Other", host: "10.0.0.2", port: 8765),
                DiscoveredHub(id: "x", name: "Pi TV", host: "fe80::1", port: 8765)]
    #expect(HubListing.dedupe(list).map(\.host) == ["192.168.1.5", "10.0.0.2"])
}

@Test(arguments: [("pitv.local", 8765), ("192.168.1.5:9000", 9000), (" host:1 ", 1)])
func manualAddressParsing(_ text: String, _ port: Int) {
    #expect(HubListing.parseManual(text)?.port == port)
}

@Test(arguments: ["", "host:0", "host:99999", "host:abc", "a:b:c", "http://x", "has space"])
func manualAddressRejectsGarbage(_ text: String) {
    #expect(HubListing.parseManual(text) == nil)
}

@Test func manualAddProbesInfo() async throws {
    let body = #"{"id":"5b6f","name":"Pi TV","api":1,"version":"0.3.0","min_client_api":1,"tls":false}"#
    let hub = try await HubListing.probe("192.168.1.9:8765") { req in
        #expect(req.url?.absoluteString == "http://192.168.1.9:8765/api/v1/info")
        return (Data(body.utf8), HTTPURLResponse(url: req.url!, statusCode: 200, httpVersion: nil, headerFields: nil)!)
    }
    #expect(hub.id == "5b6f" && hub.host == "192.168.1.9" && hub.version == "0.3.0")
}

@Test func testLaunchesMovePreferencesAsideAndNormalLaunchPutsThemBack() throws {
    let name = "tv.pi.tests-isolation-\(UUID().uuidString)"
    let defaults = try #require(UserDefaults(suiteName: name))
    let iso = TestIsolation(defaults: defaults, domain: name, backupSuite: name + ".backup")
    defaults.set("c", forKey: "layout")
    defaults.set(false, forKey: "haptics")
    #expect(!iso.restoreAfterTests(), "nothing to restore before any test launch")

    iso.enterTestLaunch()
    #expect(defaults.string(forKey: "layout") == nil, "a test launch starts clean")
    defaults.set("a", forKey: "layout") // what the test leaves behind
    iso.enterTestLaunch() // a second test launch must not save the test's state over the owner's
    defaults.set("b", forKey: "layout")
    #expect(iso.hasBackup)

    #expect(iso.restoreAfterTests())
    #expect(defaults.string(forKey: "layout") == "c")
    #expect(defaults.object(forKey: "haptics") as? Bool == false)
    #expect(!iso.hasBackup && !iso.restoreAfterTests(), "restored once, then forgotten")
}
