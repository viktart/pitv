import PiTVKit
import SwiftUI

@main
struct PiTVApp: App {
    @UIApplicationDelegateAdaptor(AppDelegate.self) private var appDelegate
    @Environment(\.scenePhase) private var scenePhase
    @State private var model = PiTVApp.makeModel()
    @State private var layoutStore = LayoutStore.shared

    /// UI tests launch with `-uitest-host host:port -uitest-token T` to start already paired, with no Keychain involved,
    /// or with `-uitest-fresh` to start unpaired (discovery and pairing kept in memory), and `-uitest-layout a|b|c|classic`
    /// to pick a layout for this launch.
    static func makeModel() -> AppModel {
        let args = ProcessInfo.processInfo.arguments
        let fresh = args.contains("-uitest-fresh")
        let paired = args.firstIndex(of: "-uitest-host").flatMap { h in args.firstIndex(of: "-uitest-token").map { (h, $0) } }
            .flatMap { h, t in h + 1 < args.count && t + 1 < args.count ? (h, t) : nil }
        // Test launches start from clean preferences (surface mode, keyboard mode, ...) so a test never depends on what an
        // earlier run or a manual session left behind. They run on the owner's real iPhone too (E17), so the preferences
        // are moved aside, not deleted, and the next normal launch puts them back.
        let isolation = Bundle.main.bundleIdentifier.map { TestIsolation(domain: $0) }
        guard fresh || paired != nil else {
            isolation?.restoreAfterTests()
            return AppModel()
        }
        isolation?.enterTestLaunch()
        if fresh { return AppModel(tokens: InMemoryTokenStore(), prefs: PrefsStore(suite: nil)) }
        guard let (h, t) = paired else { return AppModel() }
        let parts = args[h + 1].split(separator: ":")
        let tokens = InMemoryTokenStore()
        let prefs = PrefsStore(suite: nil)
        let record = HubRecord(id: "uitest-hub", name: "UITest Hub", host: String(parts[0]), port: Int(parts.dropFirst().first ?? "8765") ?? 8765)
        try? tokens.saveToken(args[t + 1], hubId: record.id)
        prefs.upsert(record)
        prefs.lastHubId = record.id
        return AppModel(tokens: tokens, prefs: prefs)
    }

    var body: some Scene {
        WindowGroup {
            RootView()
                .environment(model)
                .environment(layoutStore)
                .preferredColorScheme(.dark)
                .tint(Theme.accent)
                .task { model.startDiscovery(); if model.isPaired { model.connect() } }
                .onChange(of: scenePhase, initial: true) { _, phase in if phase == .active { QuickActions.refresh(current: layoutStore.layout) } }
        }
    }
}
