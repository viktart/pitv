import PiTVKit
import SwiftUI

/// Concept C: three tabs (Remote, Trackpad, Home) with a mini player that follows you across them, and a Home tab that
/// works like a control center (TV, input, output, AirPlay, apps, actions, system).
struct ControlCenterShell: View {
    enum Tab: String, CaseIterable, Identifiable {
        case remote = "Remote", trackpad = "Trackpad", home = "Home"
        var id: String { rawValue }
        var icon: String {
            switch self {
            case .remote: "dpad.fill"
            case .trackpad: "cursorarrow.motionlines"
            case .home: "square.grid.2x2.fill"
            }
        }
    }

    @Environment(AppModel.self) private var model
    @State private var tab: Tab = .remote
    @State private var showKeyboard = false
    @State private var showPlayer = false
    @State private var showSystem = false
    @State private var systemSummary = SystemStatusRows.summary(nil)

    var body: some View {
        Group {
            switch tab {
            case .remote: remoteTab
            case .trackpad: trackpadTab
            case .home: homeTab
            }
        }
        .dynamicTypeSize(...DynamicTypeSize.xxxLarge)
        .safeAreaInset(edge: .bottom, spacing: 0) {
            VStack(spacing: 10) {
                if model.hasMedia { MiniPlayer(onOpen: { showPlayer = true }).shadow(color: .black.opacity(0.4), radius: 12, y: 6) }
                tabBar
            }
            .padding(.horizontal, 16).padding(.bottom, 8).padding(.top, 8)
        }
        .sheet(isPresented: $showKeyboard) { KeyboardSheet() }
        .sheet(isPresented: $showPlayer) { PlayerSheet() }
        .sheet(isPresented: $showSystem) { SystemSheet() }
    }

    // MARK: tabs

    private var header: some View {
        HStack {
            ConnectionChip().layoutPriority(1)
            Spacer(minLength: 8)
            if model.isConnected { Text(statusLine).font(.footnote).foregroundStyle(Theme.textSecondary).lineLimit(1) }
            CloseAppButton()
            SettingsButton()
        }
        .frame(minHeight: 48)
    }

    /// "TV on · HDMI". Only claims what the hub actually knows (no CEC means the power state is unknown).
    private var statusLine: String {
        let power: String? = switch model.hubState?.tv.power {
        case "on": "TV on"
        case "standby": "TV standby"
        default: nil
        }
        return [power, model.hubState?.volume.sink?.name].compactMap { $0 }.joined(separator: " · ")
    }

    private var captions: DPadCaptions? { model.hubState?.foreground.app == "mpv" ? .video : nil }

    private var homeStatus: String {
        guard model.isConnected else { return model.connection.pillText }
        return ["Connected", statusLine].filter { !$0.isEmpty }.joined(separator: " · ")
    }

    private var remoteTab: some View {
        VStack(spacing: 14) {
            header
            ConnectionBanner()
            VStack(spacing: 18) {
                GeometryReader { geo in
                    DPadControl(size: max(180, min(300, geo.size.width - 48, geo.size.height)), captions: captions)
                        .frame(maxWidth: .infinity, maxHeight: .infinity)
                }
                HStack(alignment: .center, spacing: 34) {
                    VStack(spacing: 16) {
                        RoundIconButton(icon: "arrow.uturn.backward", label: "Back", size: 66, showsLabel: false) { model.key("back") }
                        RoundIconButton(icon: "keyboard", label: "Keyboard", size: 66, showsLabel: false) { showKeyboard = true }
                    }
                    VStack(spacing: 16) {
                        RoundIconButton(icon: "house", label: "Home", size: 66, showsLabel: false) { model.nav("home") }
                        PlayPauseButton(size: 66, showsLabel: false)
                    }
                    VolumeRocker()
                }
            }
            .gatedByConnection()
        }
        .padding(.horizontal, 24).padding(.top, 8)
    }

    private var trackpadTab: some View {
        VStack(spacing: 12) {
            header
            ConnectionBanner()
            Group {
                TrackpadSurface()
                PointerButtons()
                HStack(spacing: 8) {
                    RoundIconButton(icon: "keyboard", label: "Keyboard", size: 44, showsLabel: false) { showKeyboard = true }
                    Text("Keyboard").font(.subheadline.weight(.semibold)).foregroundStyle(Theme.textSecondary)
                    Spacer()
                }
            }
            .gatedByConnection()
        }
        .padding(.horizontal, 24).padding(.top, 8)
        .onAppear { UIApplication.shared.isIdleTimerDisabled = true }
        .onDisappear { UIApplication.shared.isIdleTimerDisabled = false }
    }

    private var homeTab: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 18) {
                HStack(alignment: .top) {
                    VStack(alignment: .leading, spacing: 4) {
                        Text(model.current?.name ?? "Pi TV").font(.largeTitle.weight(.bold))
                        HStack(spacing: 6) {
                            Circle().fill(model.connection.pillColor).frame(width: 7, height: 7)
                            Text(homeStatus).font(.footnote).foregroundStyle(Theme.textSecondary)
                        }
                    }
                    Spacer()
                    CloseAppButton()
                    SettingsButton()
                }
                ConnectionBanner()
                Group {
                    TVTilesView()
                    VolumeBar()
                    VStack(alignment: .leading, spacing: 10) { SectionLabel("Apps"); AppTilesView() }
                    VStack(alignment: .leading, spacing: 10) { SectionLabel("Quick actions"); ActionTilesView() }
                    systemRow
                }
                .gatedByConnection()
            }
            .padding(.horizontal, 20).padding(.top, 8)
        }
        .scrollIndicators(.hidden)
        .refreshable { await model.refreshLists() }
        .task { systemSummary = SystemStatusRows.summary(try? await model.http?.systemStatus()) }
    }

    private var systemRow: some View {
        Button { showSystem = true } label: {
            HStack(spacing: 12) {
                Image(systemName: "thermometer.medium").foregroundStyle(Theme.textSecondary)
                VStack(alignment: .leading, spacing: 1) {
                    Text("System").font(.subheadline.weight(.semibold))
                    Text(systemSummary).font(.caption).foregroundStyle(Theme.textSecondary)
                }
                Spacer()
                Image(systemName: "chevron.right").font(.footnote.weight(.semibold)).foregroundStyle(Theme.textTertiary)
            }
            .padding(.horizontal, 14).frame(minHeight: 56).background(Theme.surface.opacity(0.7), in: RoundedRectangle(cornerRadius: 16))
            .overlay(RoundedRectangle(cornerRadius: 16).strokeBorder(Theme.border, lineWidth: 1)).contentShape(Rectangle())
        }
        .buttonStyle(PressStyle()).accessibilityIdentifier("system-row")
    }

    // MARK: floating tab bar

    private var tabBar: some View {
        HStack(spacing: 4) {
            ForEach(Tab.allCases) { t in
                Button {
                    Haptics.tap(.light)
                    tab = t
                } label: {
                    VStack(spacing: 2) { Image(systemName: t.icon).font(.body); Text(t.rawValue).font(.caption2.weight(tab == t ? .semibold : .medium)) }
                        .foregroundStyle(tab == t ? Theme.accentText : Color.primary.opacity(0.8))
                        .frame(maxWidth: .infinity, maxHeight: .infinity)
                        .background(tab == t ? Theme.accentFill.opacity(0.9) : .clear, in: Capsule()).contentShape(Capsule())
                }
                .buttonStyle(.plain)
                .accessibilityLabel(t.rawValue).accessibilityAddTraits(tab == t ? .isSelected : []).accessibilityIdentifier("tab-\(t.rawValue.lowercased())")
            }
        }
        .padding(4).frame(height: 62)
        .background(Theme.surface, in: Capsule()).overlay(Capsule().strokeBorder(Theme.border, lineWidth: 1))
        .shadow(color: .black.opacity(0.4), radius: 12, y: 6)
    }
}
