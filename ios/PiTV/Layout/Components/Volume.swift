import PiTVKit
import SwiftUI

// MARK: volume

/// Mute, −, slider, +, value. One pill, as wide as the screen.
struct VolumeBar: View {
    @Environment(AppModel.self) private var model
    @State private var dragging: Double?
    @State private var lastSent = -1

    private var level: Double { dragging ?? Double(model.hubState?.volume.level ?? 0) }
    private var muted: Bool { model.hubState?.volume.muted ?? false }

    var body: some View {
        HStack(spacing: 2) {
            barButton(muted ? "speaker.slash.fill" : "speaker.fill", "Mute", id: "volume-mute") { model.volume("toggle_mute") }
                .foregroundStyle(muted ? Theme.warn : Theme.textSecondary)
            barButton("minus", "Volume down", id: "volume-down") { model.volume("step", -5) }
            Slider(value: Binding(get: { level }, set: { v in
                dragging = v
                let r = Int(v.rounded())
                if abs(r - lastSent) >= 2 { lastSent = r; model.setVolume(r) }
            }), in: 0...100) { editing in
                if !editing, let v = dragging { model.setVolume(Int(v.rounded())); dragging = nil; lastSent = -1 }
            }
            .tint(Theme.accent).accessibilityLabel("Volume").accessibilityValue("\(Int(level)) percent").accessibilityIdentifier("volume-slider")
            barButton("plus", "Volume up", id: "volume-up") { model.volume("step", 5) }
            Text("\(Int(level))").font(.subheadline.weight(.semibold).monospacedDigit()).foregroundStyle(Theme.textSecondary)
                .frame(width: 34, alignment: .trailing).padding(.trailing, 8).accessibilityHidden(true)
        }
        .padding(.horizontal, 6).frame(height: 50).background(Theme.surface, in: Capsule())
    }

    private func barButton(_ icon: String, _ label: String, id: String, _ action: @escaping () -> Void) -> some View {
        Button {
            Haptics.tap(.light)
            action()
        } label: {
            Image(systemName: icon).font(.body.weight(.semibold)).frame(width: Theme.tapTarget, height: Theme.tapTarget).contentShape(Circle())
        }
        .buttonStyle(PressStyle()).accessibilityLabel(label).accessibilityIdentifier(id)
    }
}

/// Compact − 45 + for the Adaptive bottom bar. Tapping the number mutes.
struct VolumePill: View {
    @Environment(AppModel.self) private var model
    private var muted: Bool { model.hubState?.volume.muted ?? false }

    var body: some View {
        HStack(spacing: 0) {
            button("minus", "Volume down", id: "volume-down") { model.volume("step", -5) }
            Button {
                Haptics.tap(.light)
                model.volume("toggle_mute")
            } label: {
                HStack(spacing: 5) {
                    Image(systemName: muted ? "speaker.slash.fill" : "speaker.wave.2.fill").font(.footnote)
                    Text("\(model.hubState?.volume.level ?? 0)").font(.subheadline.weight(.semibold).monospacedDigit())
                }
                .foregroundStyle(muted ? Theme.warn : Theme.textSecondary).frame(minWidth: 52, minHeight: 48).contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel(muted ? "Unmute" : "Mute").accessibilityValue("Volume \(model.hubState?.volume.level ?? 0)")
            .accessibilityIdentifier("volume-mute")
            button("plus", "Volume up", id: "volume-up") { model.volume("step", 5) }
        }
        .background(Theme.surfaceHigh, in: Capsule())
    }

    private func button(_ icon: String, _ label: String, id: String, _ action: @escaping () -> Void) -> some View {
        Button {
            Haptics.tap(.light)
            action()
        } label: {
            Image(systemName: icon).font(.body.weight(.semibold)).frame(width: Theme.tapTarget, height: 48).contentShape(Rectangle())
        }
        .buttonStyle(PressStyle()).accessibilityLabel(label).accessibilityIdentifier(id)
    }
}

/// Tall + / − under the right thumb, like the rocker on a physical remote.
struct VolumeRocker: View {
    @Environment(AppModel.self) private var model
    private var muted: Bool { model.hubState?.volume.muted ?? false }

    var body: some View {
        VStack(spacing: 0) {
            rocker("plus", "Volume up", id: "volume-up") { model.volume("step", 5) }
            Button {
                Haptics.tap(.light)
                model.volume("toggle_mute")
            } label: {
                VStack(spacing: 2) {
                    Image(systemName: muted ? "speaker.slash.fill" : "speaker.wave.2.fill").font(.caption)
                    Text("\(model.hubState?.volume.level ?? 0)").font(.footnote.weight(.bold).monospacedDigit())
                }
                .foregroundStyle(muted ? Theme.warn : Theme.textSecondary).frame(width: 66, height: 36).contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel(muted ? "Unmute" : "Mute").accessibilityValue("Volume \(model.hubState?.volume.level ?? 0)")
            .accessibilityIdentifier("volume-mute")
            rocker("minus", "Volume down", id: "volume-down") { model.volume("step", -5) }
        }
        .frame(width: 66).background(Theme.surface, in: Capsule())
    }

    private func rocker(_ icon: String, _ label: String, id: String, _ action: @escaping () -> Void) -> some View {
        Button {
            Haptics.tap(.light)
            action()
        } label: {
            Image(systemName: icon).font(.title3.weight(.semibold)).frame(width: 66, height: 56).contentShape(Rectangle())
        }
        .buttonStyle(PressStyle()).accessibilityLabel(label).accessibilityIdentifier(id)
    }
}
