import PiTVKit
import SwiftUI

struct RootView: View {
    @Environment(AppModel.self) private var model
    @Environment(LayoutStore.self) private var layoutStore
    @State private var router = UIRouter()

    var body: some View {
        ZStack {
            Theme.background.ignoresSafeArea()
            if let verdict = model.incompatible {
                UpdateView(verdict: verdict)
            } else if model.isPaired {
                shell
            } else {
                OnboardingView()
            }
        }
        .environment(router)
        .sheet(isPresented: $router.showSettings) { SettingsView() }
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

    @ViewBuilder private var shell: some View {
        switch layoutStore.layout {
        case .classic: MainTabs()
        case .oneRemote: OneRemoteShell()
        case .adaptive: AdaptiveShell()
        case .controlCenter: ControlCenterShell()
        case .adaptiveCenter: AdaptiveCenterShell()
        }
    }
}

struct StatusPill: View {
    let state: ConnectionState
    var body: some View {
        Label(state.pillText, systemImage: "circle.fill")
            .font(.caption.bold()).foregroundStyle(state.pillColor)
            .padding(.horizontal, Theme.Space.s).padding(.vertical, Theme.Space.xs)
            .background(Theme.surface, in: Capsule())
            .accessibilityLabel("Connection: \(state.pillText)")
    }
}

/// The original four-tab layout, kept as "Classic" while the new layouts are compared.
struct MainTabs: View {
    @Environment(AppModel.self) private var model
    @Environment(UIRouter.self) private var router

    var body: some View {
        TabView {
            tab("Remote", "dpad.fill") { RemoteView() }
            tab("Trackpad", "hand.point.up.left") { TrackpadView() }
            tab("Apps", "square.grid.2x2") { AppsView() }
            tab("Actions", "bolt") { ActionsView() }
        }
    }

    private func tab<C: View>(_ title: String, _ icon: String, @ViewBuilder _ content: () -> C) -> some View {
        NavigationStack {
            content()
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .navigationTitle(title)
                .toolbar {
                    ToolbarItem(placement: .topBarLeading) { StatusPill(state: model.connection) }
                    ToolbarItem(placement: .topBarTrailing) {
                        Button { router.showSettings = true } label: {
                            Image(systemName: "gearshape").frame(minWidth: Theme.tapTarget, minHeight: Theme.tapTarget)
                        }.accessibilityLabel("Settings")
                    }
                }
        }
        .tabItem { Label(title, systemImage: icon) }
    }
}
