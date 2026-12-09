import PiTVKit
import SwiftUI

/// Hub status from `/system/status`: version, temperature, memory, yt-dlp, throttling.
struct SystemStatusRows: View {
    @Environment(AppModel.self) private var model
    @State private var status: SystemStatus?

    var body: some View {
        Group {
            if let s = status {
                LabeledContent("Hub version", value: s.hubVersion)
                if let t = s.cpuTempC { LabeledContent("CPU", value: String(format: "%.0f °C", t)) }
                if let m = s.mem { LabeledContent("Memory", value: "\(m.usedMb) / \(m.totalMb) MB") }
                if let v = s.versions?.ytDlp { LabeledContent("yt-dlp", value: v) }
                if let t = s.throttled, t != "0x0" { Text("Power or thermal throttling: \(t)").foregroundStyle(Theme.danger) }
            } else {
                HStack { ProgressView(); Text("Reading status…").foregroundStyle(.secondary) }
            }
        }
        .task { status = try? await model.http?.systemStatus() }
    }

    /// One line for list rows: "48 °C · 1.2 of 8 GB".
    static func summary(_ s: SystemStatus?) -> String {
        guard let s else { return "Restart, reboot, shut down" }
        var parts: [String] = []
        if let t = s.cpuTempC { parts.append(String(format: "%.0f °C", t)) }
        if let m = s.mem { parts.append(String(format: "%.1f of %.0f GB", Double(m.usedMb) / 1024, (Double(m.totalMb) / 1024).rounded())) }
        return parts.joined(separator: " · ")
    }
}

/// System status and the power buttons, in a sheet (Concept C's Home tab and Settings both reach it).
struct SystemSheet: View {
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            Form {
                Section("Status") { SystemStatusRows() }
                Section {
                    PowerSection().listRowInsets(EdgeInsets(top: 12, leading: 16, bottom: 12, trailing: 16))
                } header: { Text("Power") } footer: { Text("These restart or turn off the Pi. They need a deliberate press and hold.") }
            }
            .scrollContentBackground(.hidden).background(Theme.background)
            .navigationTitle("System").navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .topBarTrailing) { Button("Done") { dismiss() } } }
        }
        .presentationDetents([.medium, .large])
    }
}
