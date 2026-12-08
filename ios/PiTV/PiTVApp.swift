import PiTVKit
import SwiftUI

@main
struct PiTVApp: App {
    @State private var model = PiTVApp.makeModel()

    /// UI tests launch with `-uitest-host host:port -uitest-token T` to start already paired, with no Keychain involved.
    static func makeModel() -> AppModel {
        let args = ProcessInfo.processInfo.arguments
        guard let h = args.firstIndex(of: "-uitest-host"), let t = args.firstIndex(of: "-uitest-token"), h + 1 < args.count, t + 1 < args.count else {
            return AppModel()
        }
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
                .preferredColorScheme(.dark)
                .tint(Theme.accent)
                .task { model.startDiscovery(); if model.isPaired { model.connect() } }
        }
    }
}
