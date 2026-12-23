import PiTVKit
import SwiftUI

/// Concept B: the remote follows the TV. The hub tells us what is in front (launcher, player, browser, an app) and the
/// controls change to match; Back, Home and volume stay put in the bottom bar so muscle memory survives the switch.
struct AdaptiveShell: View {
    @Environment(AppModel.self) private var model
    @State private var override: TVContext?
    @State private var alternate = false
    @State private var showKeyboard = false
    @State private var showApps = false
    @State private var showPlayer = false
    @FocusState private var typing: Bool

    private var auto: TVContext { TVContext.resolve(foreground: model.hubState?.foreground, apps: model.apps) }
    private var context: TVContext { override ?? auto }
    private var foregroundTitle: String { TVContext.title(for: model.hubState?.foreground, apps: model.apps) }

    private var statusCaption: String {
        guard model.connection == .connected else { return model.connection.pillText }
        let hub = model.current?.name ?? "Pi TV"
        return override == nil ? "On \(hub)" : "Manual · \(hub)"
    }

    var body: some View {
        VStack(spacing: 14) {
            header
            ConnectionBanner()
            Group {
                switch context {
                case .launcher: launcher
                case .app: appLayout
                case .player: player
                case .browse: browse
                }
            }
            .gatedByConnection()
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            bottomBar.gatedByConnection()
        }
        .padding(.horizontal, 24).padding(.top, 8).padding(.bottom, 12)
        .dynamicTypeSize(...DynamicTypeSize.xxxLarge)
        .onChange(of: context) { _, _ in alternate = false }
        .sheet(isPresented: $showKeyboard) { KeyboardSheet() }
        .sheet(isPresented: $showApps) { ControlSheet(initial: .apps) }
        .sheet(isPresented: $showPlayer) { PlayerSheet() }
    }

    // MARK: header

    private var header: some View {
        HStack(spacing: 10) {
            Menu {
                Button { override = nil } label: {
                    if override == nil { Label("Follow the TV", systemImage: "checkmark") } else { Text("Follow the TV") }
                }
                Divider()
                ForEach(TVContext.allCases) { c in
                    Button { override = c } label: {
                        if override == c { Label(c.title, systemImage: "checkmark") } else { Label(c.title, systemImage: c.icon) }
                    }
                }
                if model.hubs.count > 1 {
                    Divider()
                    ForEach(model.hubs) { hub in
                        Button { model.select(hub: hub) } label: {
                            if hub.id == model.current?.id { Label(hub.name, systemImage: "checkmark") } else { Text(hub.name) }
                        }
                    }
                }
            } label: {
                HStack(spacing: 12) {
                    Image(systemName: context.icon).foregroundStyle(Theme.accentText).frame(width: 40, height: 40)
                        .background(Theme.accentFill, in: RoundedRectangle(cornerRadius: 12))
                    VStack(alignment: .leading, spacing: 1) {
                        HStack(spacing: 6) {
                            Circle().fill(model.connection.pillColor).frame(width: 7, height: 7)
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
            .accessibilityLabel("Connection: \(model.connection.pillText)")
            .accessibilityValue("On the TV: \(foregroundTitle)")
            .accessibilityHint("Choose which controls to show")
            .accessibilityIdentifier("context-menu")
            if context != .app { CloseAppButton() } // the app layout has a full-width one
            SettingsButton()
        }
        .frame(minHeight: 52)
    }

    // MARK: contexts

    private var launcher: some View {
        VStack(spacing: 14) {
            pasteRow
            dpad(captions: nil)
            jumpTo
        }
    }

    private var appLayout: some View {
        VStack(spacing: 14) {
            dpad(captions: nil)
            if model.closableTitle != nil {
                Button { model.closeFront() } label: {
                    Label("Close \(foregroundTitle)", systemImage: "xmark.circle")
                        .font(.subheadline.weight(.semibold)).frame(maxWidth: .infinity, minHeight: 48)
                        .background(Theme.surface, in: RoundedRectangle(cornerRadius: 16)).foregroundStyle(Theme.textSecondary)
                }
                .buttonStyle(PressStyle()).accessibilityIdentifier("close-app")
            }
            jumpTo
        }
    }

    @ViewBuilder private var player: some View {
        if model.hasMedia && !alternate {
            ScrollView { PlayerPanel() }.scrollBounceBehavior(.basedOnSize).scrollIndicators(.hidden)
        } else {
            dpad(captions: .video)
        }
    }

    private var browse: some View {
        VStack(spacing: 12) {
            // A video in the page is playing: its controls are one tap away, and the trackpad stays.
            if model.playback?.isPage == true && model.hasMedia { MiniPlayer(onOpen: { showPlayer = true }) }
            if alternate { dpad(captions: nil) } else {
                TrackpadSurface()
                PointerButtons()
            }
            HStack(spacing: 10) {
                Image(systemName: "keyboard").foregroundStyle(Theme.accentText)
                LiveTypingField(focused: $typing).font(.subheadline)
                if typing {
                    Button {
                        Haptics.tap(.light)
                        typing = false
                    } label: {
                        Image(systemName: "keyboard.chevron.compact.down").font(.body.weight(.semibold))
                            .frame(width: Theme.tapTarget, height: Theme.tapTarget).contentShape(Rectangle())
                    }
                    .buttonStyle(PressStyle()).accessibilityLabel("Hide keyboard").accessibilityIdentifier("hide-keyboard")
                } else {
                    Text("LIVE").font(.caption.weight(.bold)).foregroundStyle(Theme.ok)
                        .padding(.horizontal, 10).frame(height: 28).background(Theme.ok.opacity(0.15), in: Capsule())
                }
            }
            .padding(.leading, 14).padding(.trailing, 6).frame(minHeight: 50)
            .background(Theme.surface, in: RoundedRectangle(cornerRadius: 16))
            .overlay(RoundedRectangle(cornerRadius: 16).strokeBorder(Theme.accent.opacity(0.35), lineWidth: 1))
            ShortcutKeys(scrolling: true)
        }
    }

    // MARK: pieces

    private func dpad(captions: DPadCaptions?) -> some View {
        GeometryReader { geo in
            DPadControl(size: max(160, min(300, geo.size.width, geo.size.height)), captions: captions).frame(maxWidth: .infinity, maxHeight: .infinity)
        }
    }

    private var pasteRow: some View {
        HStack(spacing: 12) {
            Image(systemName: "link").foregroundStyle(Theme.accentText)
            Text("Play a link from the clipboard").font(.subheadline).foregroundStyle(Theme.textSecondary).lineLimit(1)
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

    private var jumpTo: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text("Jump to").font(.subheadline.weight(.semibold))
                Spacer()
                Button("All apps") { showApps = true }.font(.footnote.weight(.semibold)).foregroundStyle(Theme.accentText).frame(minHeight: 32)
            }
            HStack(spacing: 10) {
                ForEach(model.apps.prefix(3)) { app in
                    let c = AppBadge.colors(for: app.icon)
                    Button {
                        Haptics.tap(.medium)
                        model.launch(app.id)
                    } label: {
                        VStack(spacing: 6) {
                            Image(systemName: IconMap.sf(app.icon)).foregroundStyle(c.fg).frame(width: 40, height: 40)
                                .background(c.bg, in: RoundedRectangle(cornerRadius: 11))
                            Text(app.title).font(.caption.weight(.semibold)).lineLimit(1)
                        }
                        .frame(maxWidth: .infinity, minHeight: 84).background(Theme.surface, in: RoundedRectangle(cornerRadius: 18))
                        .overlay(alignment: .topTrailing) { if app.running { Circle().fill(Theme.ok).frame(width: 8, height: 8).padding(10) } }
                        .contentShape(RoundedRectangle(cornerRadius: 18))
                    }
                    .buttonStyle(PressStyle())
                    .accessibilityLabel(app.title + (app.running ? ", running" : "")).accessibilityIdentifier("app-\(app.id)")
                }
            }
        }
    }

    private var bottomBar: some View {
        HStack(spacing: 4) {
            barButton("arrow.uturn.backward", "Back", id: "bar-back") { model.key("back") }
            barButton("house", "Home", id: "bar-home") { model.nav("home") }
            switch context {
            case .player:
                barButton(alternate ? "play.rectangle" : "dpad", alternate ? "Show player" : "Show D-pad", id: "bar-toggle") { alternate.toggle() }
            case .browse:
                barButton(alternate ? "rectangle.and.hand.point.up.left" : "dpad", alternate ? "Show trackpad" : "Show D-pad", id: "bar-toggle") {
                    alternate.toggle()
                }
            case .launcher, .app:
                barButton("keyboard", "Keyboard", id: "bar-keyboard") { showKeyboard = true }
            }
            Spacer(minLength: 0)
            VolumePill()
        }
        .padding(.horizontal, 8).frame(height: 64)
        .background(Theme.surface, in: Capsule())
    }

    private func barButton(_ icon: String, _ label: String, id: String, _ action: @escaping () -> Void) -> some View {
        Button {
            Haptics.tap(.light)
            action()
        } label: {
            Image(systemName: icon).font(.title3).frame(width: 52, height: 52).contentShape(Circle())
        }
        .buttonStyle(PressStyle()).accessibilityLabel(label).accessibilityIdentifier(id)
    }
}

/// Click, right-click and scroll buttons for people who prefer buttons over two-finger gestures. Scrolling repeats while held.
struct PointerButtons: View {
    @Environment(AppModel.self) private var model
    @AppStorage("scrollSpeed") private var scrollSpeed = 1.0

    var body: some View {
        HStack(spacing: 8) {
            button("Click", "cursorarrow.click") { model.button(.left, .click) }
            button("Right-click", "cursorarrow.click.2") { model.button(.right, .click) }
            scrollButton("Scroll up", "arrow.up", -1)
            scrollButton("Scroll down", "arrow.down", 1)
        }
    }

    private func scrollButton(_ title: String, _ icon: String, _ direction: Double) -> some View {
        HoldRepeatButton(
            step: { model.scrollPointer(dx: 0, dy: direction * scrollSpeed) },
            repeatStep: { model.scrollPointer(dx: 0, dy: direction * scrollSpeed * ScrollRepeat.fraction) },
            face: { face(title, icon, labelHidden: true) })
        .accessibilityLabel(title).accessibilityIdentifier(identifier(title))
    }

    private func face(_ title: String, _ icon: String, labelHidden: Bool) -> some View {
        Group { if labelHidden { Image(systemName: icon) } else { Label(title, systemImage: icon) } }
            .font(.footnote.weight(.semibold)).foregroundStyle(Theme.textSecondary)
            .frame(maxWidth: labelHidden ? 52 : .infinity, minHeight: 44).background(Theme.surfaceHigh, in: RoundedRectangle(cornerRadius: 14))
    }

    private func button(_ title: String, _ icon: String, _ action: @escaping () -> Void) -> some View {
        Button {
            Haptics.tap(.light)
            action()
        } label: { face(title, icon, labelHidden: false) }
        .buttonStyle(PressStyle()).accessibilityLabel(title).accessibilityIdentifier(identifier(title))
    }

    private func identifier(_ title: String) -> String { "pointer-\(title.lowercased().replacingOccurrences(of: " ", with: "-"))" }
}
