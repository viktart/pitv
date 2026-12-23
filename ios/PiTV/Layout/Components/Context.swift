import PiTVKit
import SwiftUI

/// "What is on the TV" header of the layouts that follow it: icon, hub and title, with a menu to pin the controls to one
/// context or switch TVs. Close and Settings sit on the right.
struct ContextHeader: View {
    @Environment(AppModel.self) private var model
    let context: TVContext
    @Binding var override: TVContext?
    var showsClose = true

    var body: some View {
        HStack(spacing: 10) {
            ContextMenu(
                context: context, override: override, foregroundTitle: TVContext.title(for: model.hubState?.foreground, apps: model.apps),
                connection: model.connection, hubs: model.hubs, current: model.current,
                choose: { override = $0 }, select: { model.select(hub: $0) }
            )
            .equatable()
            if showsClose { CloseAppButton() }
            SettingsButton()
        }
        .frame(minHeight: 52)
    }
}

/// Equal while what it shows is, so the position updates (one a second while playing) do not rebuild the menu while it is
/// open: a tap on an entry during a rebuild was lost. It must not read the model itself.
private struct ContextMenu: View, Equatable {
    let context: TVContext
    let override: TVContext?
    let foregroundTitle: String
    let connection: ConnectionState
    let hubs: [HubRecord]
    let current: HubRecord?
    let choose: (TVContext?) -> Void
    let select: (HubRecord) -> Void

    nonisolated static func == (a: Self, b: Self) -> Bool {
        a.context == b.context && a.override == b.override && a.foregroundTitle == b.foregroundTitle
            && a.connection == b.connection && a.hubs == b.hubs && a.current == b.current
    }

    private var statusCaption: String {
        guard connection == .connected else { return connection.pillText }
        let hub = current?.name ?? "Pi TV"
        return override == nil ? "On \(hub)" : "Manual · \(hub)"
    }

    var body: some View {
        Menu { menuItems } label: { label }
            .accessibilityLabel("Connection: \(connection.pillText)")
            .accessibilityValue("On the TV: \(foregroundTitle)")
            .accessibilityHint("Choose which controls to show")
            .accessibilityIdentifier("context-menu")
    }

    @ViewBuilder private var menuItems: some View {
        Button { choose(nil) } label: {
            if override == nil { Label("Follow the TV", systemImage: "checkmark") } else { Text("Follow the TV") }
        }
        Divider()
        ForEach(TVContext.allCases) { c in
            Button { choose(c) } label: {
                if override == c { Label(c.title, systemImage: "checkmark") } else { Label(c.title, systemImage: c.icon) }
            }
        }
        if hubs.count > 1 {
            Divider()
            ForEach(hubs) { hub in
                Button { select(hub) } label: {
                    if hub.id == current?.id { Label(hub.name, systemImage: "checkmark") } else { Text(hub.name) }
                }
            }
        }
    }

    private var label: some View {
        HStack(spacing: 12) {
            Image(systemName: context.icon).foregroundStyle(Theme.accentText).frame(width: 40, height: 40)
                .background(Theme.accentFill, in: RoundedRectangle(cornerRadius: 12))
            VStack(alignment: .leading, spacing: 1) {
                HStack(spacing: 6) {
                    Circle().fill(connection.pillColor).frame(width: 7, height: 7)
                    Text(statusCaption).font(.caption).foregroundStyle(Theme.textTertiary)
                }
                HStack(spacing: 4) {
                    Text(override == nil ? foregroundTitle : context.title).font(.title3.weight(.bold)).lineLimit(1)
                    Image(systemName: "chevron.down").font(.caption.weight(.bold)).foregroundStyle(Theme.textTertiary)
                }
            }
            Spacer(minLength: 0)
        }
        .foregroundStyle(Color.primary).contentShape(Rectangle())
    }
}

/// "Play a link from the clipboard".
struct PasteLinkRow: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        HStack(spacing: 12) {
            Image(systemName: "link").foregroundStyle(Theme.accentText)
            Text("Play a link from the clipboard").font(.subheadline).foregroundStyle(Theme.textSecondary).lineLimit(1).minimumScaleFactor(0.75)
            Spacer(minLength: 0)
            PasteButton(payloadType: String.self) { strings in
                guard let url = strings.compactMap(ShareURL.extract(from:)).first else { model.showToast("No link on the clipboard"); return }
                model.play(url: url)
            }
            .labelStyle(.titleAndIcon).buttonBorderShape(.capsule).tint(Theme.accentFill).foregroundStyle(Theme.accentText)
            .accessibilityIdentifier("paste-link")
        }
        .padding(.horizontal, 14).frame(minHeight: 52)
        .background(Theme.surface.opacity(0.6), in: RoundedRectangle(cornerRadius: 16))
        .overlay(RoundedRectangle(cornerRadius: 16).strokeBorder(Theme.border, style: StrokeStyle(lineWidth: 1, dash: [4, 3])))
    }
}

/// An icon in a layout's bottom bar.
struct BarButton: View {
    let icon: String
    let label: String
    let id: String
    let action: () -> Void

    init(icon: String, _ label: String, id: String, action: @escaping () -> Void) {
        self.icon = icon
        self.label = label
        self.id = id
        self.action = action
    }

    var body: some View {
        Button {
            Haptics.tap(.light)
            action()
        } label: {
            Image(systemName: icon).font(.title3).frame(width: 52, height: 52).contentShape(Circle())
        }
        .buttonStyle(PressStyle()).accessibilityLabel(label).accessibilityIdentifier(id)
    }
}
