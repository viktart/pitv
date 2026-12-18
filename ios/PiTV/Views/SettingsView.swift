import PiTVKit
import SwiftUI

struct SettingsView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    @AppStorage("sensitivity") private var sensitivity = 1.0
    @AppStorage("scrollSpeed") private var scrollSpeed = 1.0
    @AppStorage("naturalScroll") private var naturalScroll = true
    @AppStorage("haptics") private var haptics = true
    @AppStorage("dpadMode") private var dpadMode = "buttons"
    @State private var devices: [PairedDevice] = []
    @State private var message: String?
    @State private var addingHub = false
    @State private var forgetting = false

    var body: some View {
        NavigationStack {
            Form {
                hubSection
                Section {
                    LayoutPicker().listRowInsets(EdgeInsets(top: 10, leading: 12, bottom: 10, trailing: 12))
                } header: { Text("Layout") } footer: {
                    Text("Try them in turn. Long-press the app icon on the Home Screen to switch without opening Settings.")
                }
                Section {
                    Picker("D-pad style", selection: $dpadMode) { Text("Buttons").tag("buttons"); Text("Touch surface").tag("swipe") }
                    Toggle("Haptic feedback", isOn: $haptics)
                } header: { Text("Remote") } footer: {
                    Text("One remote has its own D-pad / Touch / Trackpad switch at the top of the screen.")
                }
                Section {
                    LabeledSlider(title: "Pointer speed", value: $sensitivity, range: 0.3...3, low: "Slow", high: "Fast")
                    LabeledSlider(title: "Scroll speed", value: $scrollSpeed, range: 0.3...3, low: "Slow", high: "Fast")
                    Toggle("Natural scrolling", isOn: $naturalScroll)
                } header: { Text("Trackpad") } footer: {
                    Text("Natural scrolling: two fingers moving up move the page up, like on iPhone.")
                }
                Section("When you share a link") {
                    Picker("Default", selection: Binding(get: { model.defaultShareMode }, set: { model.defaultShareMode = $0 })) {
                        ForEach([PlayMode.auto, .now, .queue, .browser], id: \.self) { Text($0.rawValue.capitalized).tag($0) }
                    }
                }
                Section {
                    NavigationLink("TV, audio & mirroring") { TVAudioForm() }
                    NavigationLink("System & updates") { SystemForm() }
                }
                if let message { Section { Text(message).font(.footnote).foregroundStyle(.secondary) } }
            }
            .navigationTitle("Settings")
            .toolbar { ToolbarItem(placement: .topBarTrailing) { Button("Done") { dismiss() } } }
            .task { devices = (try? await model.http?.devices()) ?? [] }
            .sheet(isPresented: $addingHub) { OnboardingView().environment(model) }
            .onChange(of: model.current?.id) { _, _ in addingHub = false }
            .confirmationDialog("Forget this TV?", isPresented: $forgetting, titleVisibility: .visible) {
                Button("Forget \(model.current?.name ?? "this hub")", role: .destructive) { model.forgetCurrentHub(); dismiss() }
            } message: { Text("You will need to pair this phone again.") }
        }
    }

    private var hubSection: some View {
        Section("TV") {
            if let hub = model.current {
                LabeledContent("Name", value: hub.name)
                LabeledContent("Address", value: "\(hub.host):\(hub.port)")
            }
            ForEach(devices) { d in
                HStack {
                    VStack(alignment: .leading) {
                        Text(d.name + (d.isSelf ? " (this phone)" : ""))
                        Text(d.platform).font(.caption).foregroundStyle(.secondary)
                    }
                    Spacer()
                    if !d.isSelf { Button("Revoke", role: .destructive) { revoke(d) } }
                }
            }
            Button("Add another Pi TV", systemImage: "plus") { addingHub = true }.frame(minHeight: Theme.tapTarget)
            Button("Forget this hub", role: .destructive) { forgetting = true }.frame(minHeight: Theme.tapTarget)
        }
    }

    private func revoke(_ d: PairedDevice) {
        Task {
            do { try await model.http?.revoke(deviceId: d.id); devices.removeAll { $0.id == d.id } } catch { message = AppModel.describe(error) }
        }
    }
}

struct LabeledSlider: View {
    let title: String
    @Binding var value: Double
    let range: ClosedRange<Double>
    let low: String
    let high: String

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack { Text(title); Spacer(); Text(String(format: "%.1f×", value)).foregroundStyle(.secondary).monospacedDigit() }
            Slider(value: $value, in: range, step: 0.1).accessibilityLabel(title).accessibilityValue(String(format: "%.1f times", value))
            HStack { Text(low); Spacer(); Text(high) }.font(.caption).foregroundStyle(.tertiary).accessibilityHidden(true)
        }
        .padding(.vertical, 2)
    }
}

// MARK: layout picker

struct LayoutPicker: View {
    @Environment(LayoutStore.self) private var store

    var body: some View {
        VStack(spacing: 10) {
            ForEach(RemoteLayout.allCases) { layout in
                let selected = store.layout == layout
                Button {
                    Haptics.tap(.medium)
                    store.layout = layout
                } label: {
                    HStack(spacing: 14) {
                        LayoutThumb(layout: layout).frame(width: 54, height: 72)
                        VStack(alignment: .leading, spacing: 3) {
                            Text(layout.title).font(.headline)
                            Text(layout.summary).font(.footnote).foregroundStyle(.secondary).multilineTextAlignment(.leading)
                        }
                        Spacer(minLength: 0)
                        Image(systemName: selected ? "checkmark.circle.fill" : "circle").font(.title3)
                            .foregroundStyle(selected ? Theme.accent : Theme.textTertiary)
                    }
                    .padding(10)
                    .background(selected ? Theme.accentFill.opacity(0.5) : Theme.surface.opacity(0.01), in: RoundedRectangle(cornerRadius: 16))
                    .overlay(RoundedRectangle(cornerRadius: 16).strokeBorder(selected ? Theme.accent : Theme.border, lineWidth: selected ? 2 : 1))
                    .contentShape(RoundedRectangle(cornerRadius: 16))
                }
                .buttonStyle(.plain)
                .accessibilityElement(children: .combine)
                .accessibilityAddTraits(selected ? [.isButton, .isSelected] : .isButton)
                .accessibilityIdentifier("layout-\(layout.rawValue)")
            }
        }
    }
}

/// A tiny wireframe of each layout, enough to tell them apart at a glance.
struct LayoutThumb: View {
    let layout: RemoteLayout
    private let ink = Theme.textTertiary.opacity(0.7)

    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 9).fill(Theme.background)
            RoundedRectangle(cornerRadius: 9).strokeBorder(Theme.border, lineWidth: 1)
            content.padding(6)
        }
    }

    private func bar(_ h: CGFloat = 4, _ w: CGFloat? = nil) -> some View { Capsule().fill(ink).frame(width: w, height: h) }
    private var disc: some View { Circle().fill(Theme.surfaceHigh).overlay(Circle().fill(Theme.accentFill).padding(10)) }

    @ViewBuilder private var content: some View {
        switch layout {
        case .classic:
            VStack(spacing: 4) {
                bar(5, 22).frame(maxWidth: .infinity, alignment: .leading)
                disc.frame(width: 30, height: 30)
                HStack(spacing: 2) { ForEach(0..<3, id: \.self) { _ in RoundedRectangle(cornerRadius: 2).fill(ink).frame(height: 7) } }
                Spacer(minLength: 0)
                HStack { ForEach(0..<4, id: \.self) { _ in Circle().fill(ink).frame(width: 5, height: 5).frame(maxWidth: .infinity) } }
            }
        case .oneRemote:
            VStack(spacing: 4) {
                bar(5, 22).frame(maxWidth: .infinity, alignment: .leading)
                RoundedRectangle(cornerRadius: 3).fill(Theme.surfaceHigh).frame(height: 7)
                disc.frame(width: 28, height: 28)
                HStack { ForEach(0..<3, id: \.self) { i in Circle().fill(i == 1 ? Theme.accent : ink).frame(width: 7, height: 7).frame(maxWidth: .infinity) } }
                bar(4)
                Spacer(minLength: 0)
                RoundedRectangle(cornerRadius: 3).fill(ink.opacity(0.6)).frame(height: 7)
            }
        case .adaptive:
            VStack(spacing: 4) {
                bar(5, 24).frame(maxWidth: .infinity, alignment: .leading)
                RoundedRectangle(cornerRadius: 3).fill(Theme.surfaceHigh).frame(height: 22)
                bar(3, 26).frame(maxWidth: .infinity, alignment: .leading)
                HStack { Circle().fill(Theme.accent).frame(width: 12, height: 12) }
                Spacer(minLength: 0)
                Capsule().fill(Theme.surfaceHigh).frame(height: 9)
            }
        case .controlCenter:
            VStack(spacing: 4) {
                bar(5, 22).frame(maxWidth: .infinity, alignment: .leading)
                disc.frame(width: 28, height: 28)
                HStack(spacing: 3) {
                    VStack(spacing: 2) { Circle().fill(ink).frame(width: 7, height: 7); Circle().fill(ink).frame(width: 7, height: 7) }
                    VStack(spacing: 2) { Circle().fill(ink).frame(width: 7, height: 7); Circle().fill(Theme.accent).frame(width: 7, height: 7) }
                    Capsule().fill(Theme.surfaceHigh).frame(width: 7, height: 16)
                }
                Spacer(minLength: 0)
                RoundedRectangle(cornerRadius: 3).fill(Theme.accentFill).frame(height: 8)
                Capsule().fill(Theme.surfaceHigh).frame(height: 9)
            }
        }
    }
}

// MARK: sub-screens

struct TVAudioForm: View {
    @Environment(AppModel.self) private var model
    @State private var sinks: [AudioSink] = []
    @State private var message: String?

    var body: some View {
        Form {
            Section("Audio output") {
                if sinks.isEmpty { Text("No outputs found").foregroundStyle(.secondary) }
                ForEach(sinks) { s in
                    Button {
                        Task { await model.setSink(s.id); sinks = await model.loadSinks() }
                    } label: {
                        HStack { Text(s.name); Spacer(); if s.isDefault { Image(systemName: "checkmark") } }
                    }.frame(minHeight: Theme.tapTarget)
                }
            }
            Section("TV") {
                if model.tvControl == .cec {
                    Button("TV on") { model.tv("wake") }.frame(minHeight: Theme.tapTarget)
                    Button("TV standby") { model.tv("standby") }.frame(minHeight: Theme.tapTarget)
                    Button("Switch TV to Pi") { model.tv("activate_input") }.frame(minHeight: Theme.tapTarget)
                } else if model.hubState != nil {
                    Text(TvControl.unavailableReason).font(.footnote).foregroundStyle(.secondary).accessibilityIdentifier("tv-unavailable")
                }
            }
            Section {
                Toggle("AirPlay receiver", isOn: Binding(get: { model.hubState?.mirroring.airplay.enabled ?? false }, set: { model.setAirPlay($0) }))
                if let c = model.hubState?.mirroring.airplay.client, model.hubState?.mirroring.airplay.active == true {
                    Text("Mirroring from \(c)").foregroundStyle(.secondary)
                }
            } header: { Text("Mirroring") } footer: {
                Text("On your iPhone: Control Center → Screen Mirroring → Pi TV. Apps with copy protection (Netflix and similar) show black when mirrored.")
            }
        }
        .navigationTitle("TV, audio & mirroring").navigationBarTitleDisplayMode(.inline)
        .task { sinks = await model.loadSinks() }
    }
}

struct SystemForm: View {
    var body: some View {
        Form {
            Section("Hub") { SystemStatusRows() }
            Section {
                PowerSection().listRowInsets(EdgeInsets(top: 12, leading: 16, bottom: 12, trailing: 16))
            } header: { Text("Power") } footer: { Text("These restart or turn off the Pi, so they need a press and hold.") }
            Section("App") { LabeledContent("App version", value: Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "?") }
        }
        .navigationTitle("System & updates").navigationBarTitleDisplayMode(.inline)
    }
}
