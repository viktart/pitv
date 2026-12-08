import PiTVKit
import SwiftUI

struct RootView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        ZStack {
            Theme.background.ignoresSafeArea()
            if model.isPaired { MainTabs() } else { OnboardingView() }
        }
        .overlay(alignment: .bottom) {
            if let t = model.lastToast {
                Text(t).padding().background(.ultraThinMaterial, in: Capsule()).padding()
                    .task { try? await Task.sleep(for: .seconds(3)); model.clearToast() }
            }
        }
        .alert("Pairing removed", isPresented: Bindable(model).revokedNotice) {
            Button("OK", role: .cancel) {}
        } message: { Text("This phone was removed from the hub. Pair it again to continue.") }
    }
}

struct StatusPill: View {
    let state: ConnectionState
    var body: some View {
        let (text, color): (String, Color) = switch state {
        case .connected: ("Connected", Theme.ok)
        case .connecting, .reconnecting: ("Reconnecting…", .orange)
        case .offline, .revoked: ("Offline", Theme.danger)
        }
        Label(text, systemImage: "circle.fill")
            .font(.caption.bold()).foregroundStyle(color)
            .padding(.horizontal, Theme.Space.s).padding(.vertical, Theme.Space.xs)
            .background(Theme.surface, in: Capsule())
            .accessibilityLabel("Connection: \(text)")
    }
}

struct MainTabs: View {
    @Environment(AppModel.self) private var model
    @State private var showSettings = false

    var body: some View {
        TabView {
            tab("Remote", "dpad.fill") { RemoteView() }
            tab("Trackpad", "hand.point.up.left") { TrackpadView() }
            tab("Apps", "square.grid.2x2") { AppsView() }
            tab("Actions", "bolt") { ActionsView() }
        }
        .sheet(isPresented: $showSettings) { SettingsView() }
    }

    private func tab<C: View>(_ title: String, _ icon: String, @ViewBuilder _ content: () -> C) -> some View {
        NavigationStack {
            content()
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .navigationTitle(title)
                .toolbar {
                    ToolbarItem(placement: .topBarLeading) { StatusPill(state: model.connection) }
                    ToolbarItem(placement: .topBarTrailing) {
                        Button { showSettings = true } label: {
                            Image(systemName: "gearshape").frame(minWidth: Theme.tapTarget, minHeight: Theme.tapTarget)
                        }.accessibilityLabel("Settings")
                    }
                }
        }
        .tabItem { Label(title, systemImage: icon) }
    }
}
