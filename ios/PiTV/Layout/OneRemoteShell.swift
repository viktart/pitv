import PiTVKit
import SwiftUI

enum SurfaceMode: String, CaseIterable, Identifiable {
    case dpad = "D-pad", touch = "Touch", trackpad = "Trackpad"
    var id: String { rawValue }
}

/// Concept A: one screen, nothing scrolls, nothing moves when playback starts. The top slot shows what the TV is doing,
/// one surface switches between D-pad, touch and trackpad, and apps / actions / TV controls live behind the dock.
struct OneRemoteShell: View {
    @Environment(AppModel.self) private var model
    @AppStorage("surfaceMode") private var surfaceRaw = SurfaceMode.dpad.rawValue
    @State private var controlSheet: ControlSection?
    @State private var showKeyboard = false
    @State private var showPlayer = false

    private var surface: SurfaceMode { SurfaceMode(rawValue: surfaceRaw) ?? .dpad }
    private var captions: DPadCaptions? { model.hubState?.foreground.app == "mpv" ? .video : nil }

    var body: some View {
        VStack(spacing: 12) {
            HStack { ConnectionChip(); Spacer(); CloseAppButton(); SettingsButton() }.frame(minHeight: 44)
            if model.showsAppStrip {
                AppStripSlot(onOpen: { showPlayer = true })
            } else {
                OnTVSlot(onOpenPlayer: { showPlayer = true })
            }
            ConnectionBanner()
            controls.gatedByConnection()
        }
        .padding(.horizontal, 24).padding(.top, 8).padding(.bottom, 12)
        .dynamicTypeSize(...DynamicTypeSize.xxxLarge)
        .sheet(item: $controlSheet) { ControlSheet(initial: $0) }
        .sheet(isPresented: $showKeyboard) { KeyboardSheet() }
        .sheet(isPresented: $showPlayer) { PlayerSheet() }
    }

    private var controls: some View {
        VStack(spacing: 12) {
            Picker("Control surface", selection: $surfaceRaw) { ForEach(SurfaceMode.allCases) { Text($0.rawValue).tag($0.rawValue) } }
                .pickerStyle(.segmented).accessibilityIdentifier("surface-picker")
            surfaceView.frame(maxWidth: .infinity, maxHeight: .infinity)
            HStack(alignment: .top) {
                RoundIconButton(icon: "arrow.uturn.backward", label: "Back") { model.key("back") }
                Spacer()
                RoundIconButton(icon: "house", label: "Home") { model.nav("home") }
                Spacer()
                PlayPauseButton(size: 72).padding(.top, -6)
                Spacer()
                RoundIconButton(icon: "keyboard", label: "Keyboard") { showKeyboard = true }
            }
            .padding(.horizontal, 6)
            VolumeBar()
            dock
        }
    }

    @ViewBuilder private var surfaceView: some View {
        switch surface {
        case .dpad:
            GeometryReader { geo in
                DPadControl(size: max(160, min(300, geo.size.width, geo.size.height)), captions: captions)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            }
        case .touch: TouchSurface()
        case .trackpad: TrackpadSurface()
        }
    }

    private var dock: some View {
        HStack(spacing: 0) {
            dockButton("Apps", "square.grid.2x2", .apps)
            dockButton("Actions", "bolt", .actions)
            dockButton("TV & audio", "tv", .tv)
        }
        .frame(height: 58).background(Theme.surface.opacity(0.6), in: RoundedRectangle(cornerRadius: 20))
        .overlay(RoundedRectangle(cornerRadius: 20).strokeBorder(Theme.border, lineWidth: 1))
    }

    private func dockButton(_ title: String, _ icon: String, _ section: ControlSection) -> some View {
        Button {
            Haptics.tap(.light)
            controlSheet = section
        } label: {
            VStack(spacing: 3) { Image(systemName: icon).font(.body); Text(title).font(.caption) }
                .foregroundStyle(Color.primary.opacity(0.85)).frame(maxWidth: .infinity, maxHeight: .infinity).contentShape(Rectangle())
        }
        .buttonStyle(PressStyle())
        .accessibilityLabel(title).accessibilityIdentifier("dock-\(section.rawValue)")
    }
}
