import PiTVKit
import SwiftUI

@main
struct PiTVApp: App {
    @UIApplicationDelegateAdaptor(AppDelegate.self) private var appDelegate
    @Environment(\.scenePhase) private var scenePhase
    @State private var model = PiTVApp.makeModel()
    @State private var layoutStore = LayoutStore.shared

    /// UI tests launch with `-uitest-host host:port -uitest-token T` to start already paired, with no Keychain involved,
    /// and `-uitest-layout a|b|c|classic` to pick a layout for this launch.
    static func makeModel() -> AppModel {
        let args = ProcessInfo.processInfo.arguments
        guard let h = args.firstIndex(of: "-uitest-host"), let t = args.firstIndex(of: "-uitest-token"), h + 1 < args.count, t + 1 < args.count else {
            return AppModel()
        }
        // UI-test launches start from clean preferences (surface mode, keyboard mode, ...) so a test never depends on
        // what an earlier run or a manual session left behind. Production launches never reach this branch.
        if let bundleID = Bundle.main.bundleIdentifier { UserDefaults.standard.removePersistentDomain(forName: bundleID) }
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
