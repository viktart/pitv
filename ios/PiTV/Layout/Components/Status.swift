import PiTVKit
import SwiftUI

// MARK: connection

extension ConnectionState {
    var pillText: String {
        switch self {
        case .connected: "Connected"
        case .connecting, .reconnecting: "Reconnecting…"
        case .offline, .revoked: "Offline"
        }
    }

    var pillColor: Color {
        switch self {
        case .connected: Theme.ok
        case .connecting, .reconnecting: Theme.warn
        case .offline, .revoked: Theme.danger
        }
    }
}

/// "● Pi TV ⌄": which TV this is, whether it is reachable, and a menu to switch TVs.
struct ConnectionChip: View {
    @Environment(AppModel.self) private var model
    var subtitle: String?

    var body: some View {
        Menu {
            ForEach(model.hubs) { hub in
                Button { model.select(hub: hub) } label: {
                    if hub.id == model.current?.id { Label(hub.name, systemImage: "checkmark") } else { Text(hub.name) }
                }
            }
        } label: {
            HStack(spacing: 8) {
                Circle().fill(model.connection.pillColor).frame(width: 9, height: 9)
                Text(model.current?.name ?? "Pi TV").font(.headline).lineLimit(1)
                if model.connection != .connected {
                    Text(model.connection.pillText).font(.footnote).foregroundStyle(model.connection.pillColor)
                }
                Image(systemName: "chevron.down").font(.caption.weight(.bold)).foregroundStyle(Theme.textSecondary)
            }
            .padding(.leading, 12).padding(.trailing, 14).frame(minHeight: 40)
            .background(model.connection == .connected ? Theme.surface : Theme.warnFill, in: Capsule())
            .foregroundStyle(Color.primary)
        }
        .accessibilityLabel("Connection: \(model.connection.pillText)")
        .accessibilityValue(model.current?.name ?? "")
        .accessibilityHint("Switch TV")
        .accessibilityIdentifier("connection-chip")
    }
}

struct SettingsButton: View {
    @Environment(UIRouter.self) private var router
    var body: some View {
        Button { router.showSettings = true } label: {
            Image(systemName: "slider.horizontal.3").font(.body.weight(.semibold)).foregroundStyle(Theme.textSecondary)
                .frame(width: Theme.tapTarget, height: Theme.tapTarget).background(Theme.surface, in: Circle())
        }
        .buttonStyle(PressStyle())
        .accessibilityLabel("Settings")
        .accessibilityIdentifier("settings-button")
    }
}

/// Closes whatever is in front on the TV (an app, the browser, the video). Not there on the home screen.
struct CloseAppButton: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        if let title = model.closableTitle {
            Button {
                Haptics.tap(.medium)
                model.closeFront()
            } label: {
                Image(systemName: "xmark").font(.body.weight(.semibold)).foregroundStyle(Theme.textSecondary)
                    .frame(width: Theme.tapTarget, height: Theme.tapTarget).background(Theme.surface, in: Circle())
            }
            .buttonStyle(PressStyle())
            .accessibilityLabel("Close \(title)")
            .accessibilityIdentifier("close-app")
        }
    }
}

/// Shown while the hub is unreachable: says what is going on, offers Retry/Switch TV and the usual causes.
/// `AppModel.offlineNoticeVisible` adds the short delay, so a normal connect at launch doesn't flash it.
struct ConnectionBanner: View {
    @Environment(AppModel.self) private var model
    @State private var showHelp = false

    var body: some View {
        if model.offlineNoticeVisible && !model.isConnected && model.connection != .revoked { card }
    }

    private var card: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(alignment: .top, spacing: 12) {
                ProgressView().tint(Theme.warn).padding(.top, 2)
                VStack(alignment: .leading, spacing: 3) {
                    Text("Can't reach \(model.current?.name ?? "Pi TV")").font(.headline)
                    Text("Trying again every few seconds. Buttons are paused so nothing fires twice when it comes back.")
                        .font(.subheadline).foregroundStyle(Theme.textSecondary)
                }
            }
            HStack(spacing: 8) {
                Button { model.connect() } label: {
                    Text("Retry now").font(.subheadline.weight(.bold)).foregroundStyle(Color(red: 0.1, green: 0.07, blue: 0.02))
                        .frame(maxWidth: .infinity, minHeight: 44).background(Theme.warn, in: RoundedRectangle(cornerRadius: 14))
                }
                .buttonStyle(PressStyle()).accessibilityIdentifier("retry-now")
                if model.hubs.count > 1 {
                    Menu {
                        ForEach(model.hubs.filter { $0.id != model.current?.id }) { hub in Button(hub.name) { model.select(hub: hub) } }
                    } label: {
                        Text("Switch TV").font(.subheadline.weight(.semibold)).frame(maxWidth: .infinity, minHeight: 44)
                            .background(Theme.surfaceHigh, in: RoundedRectangle(cornerRadius: 14)).foregroundStyle(Color.primary)
                    }
                }
            }
            DisclosureGroup("If it doesn't come back", isExpanded: $showHelp) {
                VStack(alignment: .leading, spacing: 8) {
                    Text("1  Is the phone on the same Wi-Fi as the Pi?")
                    Text("2  Is the Pi powered on? The TV can be off.")
                    Text("3  Removed from the hub? Forget it in Settings and pair again.")
                }
                .font(.subheadline).foregroundStyle(Theme.textSecondary).frame(maxWidth: .infinity, alignment: .leading).padding(.top, 6)
            }
            .font(.subheadline.weight(.semibold)).tint(Theme.textSecondary)
        }
        .padding(16)
        .background(Theme.warnFill, in: RoundedRectangle(cornerRadius: 20))
        .overlay(RoundedRectangle(cornerRadius: 20).strokeBorder(Theme.warn.opacity(0.35), lineWidth: 1))
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("connection-banner")
        .transition(.opacity)
    }
}

/// Controls stop responding while the hub is unreachable (a queued press must not fire when it comes back).
struct ConnectionGate: ViewModifier {
    @Environment(AppModel.self) private var model
    func body(content: Content) -> some View {
        content
            .disabled(!model.isConnected)
            .opacity(model.isConnected ? 1 : 0.4)
            .animation(.easeOut(duration: 0.2), value: model.isConnected)
    }
}

extension View {
    func gatedByConnection() -> some View { modifier(ConnectionGate()) }
}
