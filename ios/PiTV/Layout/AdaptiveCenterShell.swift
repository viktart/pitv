import PiTVKit
import SwiftUI

/// Concept D: Adaptive's middle, which follows the TV, over Control center's reach. Everything below the middle stays in
/// the same place whatever the TV shows: app and action shortcuts, TV power, keyboard, D-pad or trackpad, the full control
/// center, and Back, Home, play/pause and volume.
struct AdaptiveCenterShell: View {
    @Environment(AppModel.self) private var model
    @State private var override: TVContext?
    @State private var alternate = false
    @State private var showKeyboard = false
    @State private var showCenter = false
    @State private var showPlayer = false

    private var context: TVContext { override ?? TVContext.resolve(foreground: model.hubState?.foreground, apps: model.apps) }
    private var surfaces: MainSurface.Pair { MainSurface.pair(for: context, hasMedia: model.hasMedia) }
    private var surface: MainSurface { alternate ? surfaces.other : surfaces.main }
    private var otherSurface: MainSurface { alternate ? surfaces.main : surfaces.other }
    private var sheetOpen: Bool { showKeyboard || showCenter || showPlayer }

    var body: some View {
        VStack(spacing: 12) {
            ContextHeader(context: context, override: $override)
            ConnectionBanner()
            VStack(spacing: 12) {
                topSlot
                main.frame(maxWidth: .infinity, maxHeight: .infinity)
                ShortcutStrip(presentsOutput: !sheetOpen)
                quickRow
                bottomBar
            }
            .gatedByConnection()
        }
        .padding(.horizontal, 20).padding(.top, 8).padding(.bottom, 12)
        .dynamicTypeSize(...DynamicTypeSize.xxxLarge)
        .onChange(of: context) { _, _ in alternate = false }
        .onChange(of: surfaces) { _, _ in alternate = false }
        .sheet(isPresented: $showKeyboard) { KeyboardSheet() }
        .sheet(isPresented: $showCenter) { ControlCenterSheet() }
        .sheet(isPresented: $showPlayer) { PlayerSheet() }
    }

    /// What is playing takes the paste row's place, so the D-pad does not move when a video starts.
    @ViewBuilder private var topSlot: some View {
        if model.showsAppStrip && surface != .player {
            AppStripSlot(onOpen: { showPlayer = true })
        } else if model.hasMedia {
            if surface != .player { MiniPlayer(onOpen: { showPlayer = true }) } // the full player shows the same
        } else if context == .launcher {
            PasteLinkRow().frame(height: 60)
        }
    }

    @ViewBuilder private var main: some View {
        switch surface {
        case .player:
            ScrollView { PlayerPanel() }.scrollBounceBehavior(.basedOnSize).scrollIndicators(.hidden)
        case .dpad:
            GeometryReader { geo in
                DPadControl(size: max(160, min(300, geo.size.width, geo.size.height)),
                            captions: model.hubState?.foreground.app == "mpv" ? .video : nil)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            }
        case .trackpad:
            VStack(spacing: 12) {
                TrackpadSurface()
                PointerButtons()
            }
            .onAppear { UIApplication.shared.isIdleTimerDisabled = true }
            .onDisappear { UIApplication.shared.isIdleTimerDisabled = false }
        }
    }

    private var quickRow: some View {
        HStack(spacing: 10) {
            if model.tvControl == .cec {
                QuickTile(icon: "power", title: "TV", active: model.tvIsOn, id: "quick-tv") { model.toggleTV() }
                    .accessibilityValue(model.tvIsOn ? "On" : "Standby")
            }
            QuickTile(icon: "keyboard", title: "Keyboard", id: "quick-keyboard") { showKeyboard = true }
            QuickTile(icon: otherSurface.icon, title: otherSurface.title, id: "quick-surface") { alternate.toggle() }
                .accessibilityLabel("Show \(otherSurface.title)")
            QuickTile(icon: "switch.2", title: "Controls", id: "quick-controls") { showCenter = true }
                .accessibilityHint("TV, audio, apps, actions and system")
        }
    }

    private var bottomBar: some View {
        HStack(spacing: 4) {
            BarButton(icon: "arrow.uturn.backward", "Back", id: "bar-back") { model.key("back") }
            BarButton(icon: "house", "Home", id: "bar-home") { model.nav("home") }
            PlayPauseButton(size: 48, showsLabel: false)
            Spacer(minLength: 0)
            VolumePill()
        }
        .padding(.horizontal, 8).frame(height: 64)
        .background(Theme.surface, in: Capsule())
    }
}

/// A small tile in the quick row: icon over its name, as wide as its neighbours.
private struct QuickTile: View {
    let icon: String
    let title: String
    var active = false
    let id: String
    let action: () -> Void

    var body: some View {
        Button {
            Haptics.tap(.medium)
            action()
        } label: {
            VStack(spacing: 4) {
                Image(systemName: icon).font(.body.weight(.semibold)).frame(height: 20)
                Text(title).font(.caption.weight(.semibold)).lineLimit(1).minimumScaleFactor(0.8)
            }
            .padding(.horizontal, 4).frame(maxWidth: .infinity, minHeight: 56)
            .foregroundStyle(active ? Color(red: 0.04, green: 0.08, blue: 0.15) : Color.primary)
            .background(active ? Theme.accent : Theme.surface, in: RoundedRectangle(cornerRadius: 18))
            .contentShape(RoundedRectangle(cornerRadius: 18))
        }
        .buttonStyle(PressStyle())
        .accessibilityLabel(title).accessibilityIdentifier(id)
        .accessibilityAddTraits(active ? .isSelected : [])
    }
}

/// One tap to any app and to the quick actions that don't ask first; the ones that do are in the control center.
private struct ShortcutStrip: View {
    @Environment(AppModel.self) private var model
    /// Off while a sheet is open: that sheet, or nobody, shows an action's output.
    var presentsOutput: Bool

    var body: some View {
        ScrollView(.horizontal) {
            HStack(spacing: 8) {
                ForEach(model.apps) { app in
                    chip(app.title, icon: IconMap.sf(app.icon), tint: AppBadge.colors(for: app.icon).fg, running: app.running) { model.launch(app.id) }
                        .accessibilityLabel(app.title + (app.running ? ", running" : "")).accessibilityIdentifier("chip-\(app.id)")
                }
                // Leaving the launcher must always be possible (FR-TV-05), even if apps.yaml has no Desktop entry.
                if !model.apps.contains(where: { $0.id == "desktop" }) {
                    chip("Desktop", icon: "desktopcomputer", tint: AppBadge.colors(for: "desktop_windows").fg) { model.nav("desktop") }
                        .accessibilityIdentifier("chip-desktop")
                }
                ForEach(QuickActionList.shortcuts(model.actions)) { a in
                    chip(a.title, icon: IconMap.sf(a.icon), tint: Theme.accentText, busy: model.runningActions.contains(a.id)) { model.run(a) }
                        .disabled(model.runningActions.contains(a.id)).accessibilityIdentifier("chip-\(a.id)")
                }
            }
        }
        .scrollIndicators(.hidden)
        .contentMargins(.horizontal, 20, for: .scrollContent)
        .padding(.horizontal, -20) // chips scroll to the screen's edge, so a cut-off one shows there is more
        .actionOutputSheet(enabled: presentsOutput)
    }

    private func chip(_ title: String, icon: String, tint: Color, running: Bool = false, busy: Bool = false, _ action: @escaping () -> Void) -> some View {
        Button {
            Haptics.tap(.medium)
            action()
        } label: {
            HStack(spacing: 8) {
                if busy { ProgressView().controlSize(.small) } else { Image(systemName: icon).foregroundStyle(tint) }
                Text(title).lineLimit(1)
                if running { Circle().fill(Theme.ok).frame(width: 7, height: 7) }
            }
            .font(.subheadline.weight(.semibold)).foregroundStyle(Color.primary)
            .padding(.horizontal, 14).frame(minHeight: Theme.tapTarget)
            .background(Theme.surface, in: Capsule()).contentShape(Capsule())
        }
        .buttonStyle(PressStyle())
    }
}
