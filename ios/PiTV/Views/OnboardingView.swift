import PiTVKit
import SwiftUI

struct OnboardingView: View {
    @Environment(AppModel.self) private var model
    @State private var manual = ""
    @State private var manualError: String?
    @State private var selected: DiscoveredHub?

    var body: some View {
        NavigationStack {
            List {
                Section("Pi TV on your network") {
                    if model.discovered.isEmpty {
                        HStack { ProgressView(); Text("Searching…").foregroundStyle(.secondary) }
                    }
                    ForEach(model.discovered) { hub in
                        Button { selected = hub } label: {
                            VStack(alignment: .leading) {
                                Text(hub.name).font(Theme.body)
                                Text("\(hub.host)" + (hub.version.map { " · v\($0)" } ?? "")).font(.caption).foregroundStyle(.secondary)
                            }.frame(minHeight: Theme.tapTarget, alignment: .leading)
                        }
                    }
                }
                Section("Add manually") {
                    TextField("host or host:port", text: $manual)
                        .textInputAutocapitalization(.never).autocorrectionDisabled().keyboardType(.URL)
                    if let manualError { Text(manualError).font(.caption).foregroundStyle(Theme.danger) }
                    Button("Add") {
                        Task {
                            do { try await model.addManual(manual); manual = ""; manualError = nil }
                            catch { manualError = AppModel.describe(error) }
                        }
                    }.frame(minHeight: Theme.tapTarget).disabled(manual.isEmpty)
                }
            }
            .scrollContentBackground(.hidden)
            .navigationTitle("Pair with Pi TV")
            .sheet(item: $selected, onDismiss: { model.cancelPairing() }) { hub in PairingView(hub: hub) }
        }
    }
}

struct PairingView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    let hub: DiscoveredHub
    @State private var code = ""
    @FocusState private var focused: Bool

    var body: some View {
        VStack(spacing: Theme.Space.l) {
            Text(hub.name).font(Theme.title)
            switch model.pairing {
            case .idle: ProgressView()
            case .entering, .invalid:
                Text("Enter the 6-digit code shown on your TV").multilineTextAlignment(.center)
                TextField("000000", text: $code)
                    .font(Theme.code).multilineTextAlignment(.center).keyboardType(.numberPad).focused($focused)
                    .onChange(of: code) { _, new in
                        code = String(new.filter(\.isNumber).prefix(6))
                        if code.count == 6 { Task { await model.confirmPairing(code: code) } }
                    }
                    .accessibilityLabel("Pairing code")
                if case .invalid(let left) = model.pairing {
                    Text(left.map { "Wrong code. \($0) attempts left." } ?? "Wrong code.").foregroundStyle(Theme.danger)
                }
            case .expired:
                Text("The code expired.").foregroundStyle(Theme.danger)
                Button("Start again") { code = ""; Task { await model.beginPairing(with: hub, deviceName: UIDevice.current.name) } }.frame(minHeight: Theme.tapTarget)
            case .locked(let s):
                Text("Too many attempts. Try again in \(s) s.").foregroundStyle(Theme.danger)
            case .failed(let msg):
                Text(msg).foregroundStyle(Theme.danger).multilineTextAlignment(.center)
            }
            Button("Cancel") { dismiss() }.frame(minHeight: Theme.tapTarget)
        }
        .padding(Theme.Space.l)
        .task { await model.beginPairing(with: hub, deviceName: UIDevice.current.name); focused = true }
    }
}
