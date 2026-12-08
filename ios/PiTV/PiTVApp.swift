import SwiftUI

@main
struct PiTVApp: App {
    @State private var model = AppModel()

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
