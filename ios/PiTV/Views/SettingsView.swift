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
    @State private var status: SystemStatus?
    @State private var sinks: [JSONValue] = []
    @State private var confirm: String?
    @State private var message: String?

    var body: some View {
        NavigationStack {
            Form {
                hubSection
                Section("Input") {
                    Picker("D-pad", selection: $dpadMode) { Text("Buttons").tag("buttons"); Text("Swipe pad").tag("swipe") }
                    VStack(alignment: .leading) { Text("Pointer sensitivity"); Slider(value: $sensitivity, in: 0.3...3) }
                    VStack(alignment: .leading) { Text("Scroll speed"); Slider(value: $scrollSpeed, in: 0.3...3) }
                    Toggle("Natural scrolling", isOn: $naturalScroll)
                    Toggle("Haptic feedback", isOn: $haptics)
                }
                Section("Playback") {
                    @Bindable var m = model
                    Picker("Share default", selection: Binding(get: { model.defaultShareMode }, set: { model.defaultShareMode = $0 })) {
                        ForEach([PlayMode.auto, .now, .queue, .browser], id: \.self) { Text($0.rawValue.capitalized).tag($0) }
                    }
                }
                Section {
                    Toggle("AirPlay receiver", isOn: Binding(
                        get: { model.hubState?.mirroring.airplay.enabled ?? false },
                        set: { on in Task { _ = await model.sendCommand("mirror", .object(["op": .string(on ? "airplay_enable" : "airplay_disable")])) } }
                    ))
                    if let c = model.hubState?.mirroring.airplay.client, model.hubState?.mirroring.airplay.active == true { Text("Mirroring from \(c)").foregroundStyle(.secondary) }
                } header: { Text("Mirroring") } footer: {
                    Text("On your iPhone: Control Center → Screen Mirroring → Pi TV. Apps with copy protection (Netflix and similar) show black when mirrored.")
                }
                Section("TV and audio") {
                    ForEach(Array(sinks.enumerated()), id: \.offset) { _, s in
                        Button {
                            if let id = s["id"]?.stringValue { Task { _ = await model.sendCommand("audio_output", .object(["op": "set", "sink_id": .string(id)])); await loadSinks() } }
                        } label: {
                            HStack { Text(s["name"]?.stringValue ?? "?"); Spacer(); if s["default"]?.boolValue == true { Image(systemName: "checkmark") } }
                        }.frame(minHeight: Theme.tapTarget)
                    }
                    Button("TV on") { tv("wake") }.frame(minHeight: Theme.tapTarget)
                    Button("TV standby") { tv("standby") }.frame(minHeight: Theme.tapTarget)
                    Button("Switch TV to Pi") { tv("activate_input") }.frame(minHeight: Theme.tapTarget)
                }
                systemSection
                if let message { Section { Text(message).font(.footnote).foregroundStyle(.secondary) } }
            }
            .navigationTitle("Settings")
            .toolbar { ToolbarItem(placement: .topBarTrailing) { Button("Done") { dismiss() } } }
            .task { await load() }
            .confirmationDialog("Are you sure?", isPresented: Binding(get: { confirm != nil }, set: { if !$0 { confirm = nil } }), presenting: confirm) { op in
                Button(op.capitalized.replacingOccurrences(of: "_", with: " "), role: .destructive) {
                    Task { _ = await model.sendCommand("system", .object(["op": .string(op), "confirm": true])) }
                }
            }
        }
    }

    private var hubSection: some View {
        Section("Hub") {
            if let hub = model.current {
                LabeledContent("Name", value: hub.name)
                LabeledContent("Address", value: "\(hub.host):\(hub.port)")
            }
            ForEach(devices) { d in
                HStack {
                    VStack(alignment: .leading) { Text(d.name + (d.isSelf ? " (this phone)" : "")); Text(d.platform).font(.caption).foregroundStyle(.secondary) }
                    Spacer()
                    if !d.isSelf { Button("Revoke", role: .destructive) { revoke(d) } }
                }
            }
            Button("Forget this hub", role: .destructive) { model.forgetCurrentHub(); dismiss() }.frame(minHeight: Theme.tapTarget)
        }
    }

    private var systemSection: some View {
        Section("System") {
            if let s = status {
                LabeledContent("Hub version", value: s.hubVersion)
                if let t = s.cpuTempC { LabeledContent("CPU", value: String(format: "%.0f °C", t)) }
                if let m = s.mem { LabeledContent("Memory", value: "\(m.usedMb) / \(m.totalMb) MB") }
                if let v = s.versions?.ytDlp { LabeledContent("yt-dlp", value: v) }
                if let t = s.throttled, t != "0x0" { Text("Power or thermal throttling: \(t)").foregroundStyle(Theme.danger) }
            }
            Button("Restart hub", role: .destructive) { confirm = "restart_hub" }.frame(minHeight: Theme.tapTarget)
            Button("Reboot Pi", role: .destructive) { confirm = "reboot" }.frame(minHeight: Theme.tapTarget)
            Button("Shut down Pi", role: .destructive) { confirm = "shutdown" }.frame(minHeight: Theme.tapTarget)
            LabeledContent("App version", value: Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "?")
        }
    }

    private func tv(_ op: String) { Task { if case .failure(let e) = await model.sendCommand("tv", .object(["op": .string(op)])) { message = AppModel.describe(e) } } }

    private func revoke(_ d: PairedDevice) {
        Task {
            do { try await model.http?.revoke(deviceId: d.id); devices.removeAll { $0.id == d.id } } catch { message = AppModel.describe(error) }
        }
    }

    private func load() async {
        if let http = model.http {
            devices = (try? await http.devices()) ?? []
            status = try? await http.systemStatus()
        }
        await loadSinks()
    }

    private func loadSinks() async {
        if case .success(let ack) = await model.sendCommand("audio_output", .object(["op": "list"])), case .array(let a)? = ack.result?["sinks"] { sinks = a }
    }
}
