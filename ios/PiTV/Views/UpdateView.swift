import PiTVKit
import SwiftUI

/// E09-S04: the app and the hub speak different protocol versions, so there is no remote to show.
struct UpdateView: View {
    @Environment(AppModel.self) private var model
    let verdict: Compatibility

    var body: some View {
        VStack(spacing: Theme.Space.m) {
            Image(systemName: "arrow.triangle.2.circlepath").font(.largeTitle).foregroundStyle(.secondary)
            Text(verdict == .updateApp ? "Update the app" : "Update the hub").font(.title2.bold())
                .accessibilityIdentifier("incompatible")
            Text(verdict == .updateApp
                ? "This TV runs a newer Pi TV than this app understands. Install the current app, then try again."
                : "This app needs a newer Pi TV on the Raspberry Pi. Update Pi TV there, then try again.")
                .multilineTextAlignment(.center).foregroundStyle(.secondary)
            Button("Try again") { model.retryCompatibility() }.buttonStyle(.borderedProminent)
            if model.isPaired { Button("Forget this TV", role: .destructive) { model.forgetCurrentHub() } }
        }
        .padding(Theme.Space.m)
    }
}
