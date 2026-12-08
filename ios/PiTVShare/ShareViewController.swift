import PiTVKit
import SwiftUI
import UIKit
import UniformTypeIdentifiers

/// "Send to Pi TV": one sheet, three modes. Reuses PiTVKit for storage, URL extraction and the retrying HTTP call.
final class ShareViewController: UIViewController {
    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .clear
        let host = UIHostingController(rootView: ShareView(items: extensionContext?.inputItems as? [NSExtensionItem] ?? [], done: { [weak self] in
            self?.extensionContext?.completeRequest(returningItems: nil)
        }))
        host.view.backgroundColor = .clear
        addChild(host); view.addSubview(host.view)
        host.view.frame = view.bounds; host.view.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        host.didMove(toParent: self)
    }
}

struct ShareView: View {
    let items: [NSExtensionItem]
    let done: () -> Void

    private let prefs = PrefsStore(suite: Bundle.main.object(forInfoDictionaryKey: "PiTVAppGroup") as? String)
    private let tokens = KeychainTokenStore(accessGroup: (Bundle.main.object(forInfoDictionaryKey: "PiTVKeychainGroup") as? String).flatMap { $0.hasPrefix("$") ? nil : $0 })

    @State private var url: URL?
    @State private var hubId: String?
    @State private var state: ViewState = .choosing
    @AppStorage("shareOneTap") private var oneTap = false
    @State private var always = false

    enum ViewState: Equatable { case choosing, sending, done, repair, error(String) }

    var body: some View {
        VStack(spacing: 16) {
            switch state {
            case .choosing:
                Text("Send to Pi TV").font(.headline)
                if prefs.hubs.count > 1 {
                    Picker("Hub", selection: Binding(get: { hubId ?? prefs.lastHubId ?? prefs.hubs.first?.id ?? "" }, set: { hubId = $0 })) {
                        ForEach(prefs.hubs) { Text($0.name).tag($0.id) }
                    }
                } else if let h = prefs.hubs.first { Text(h.name).foregroundStyle(.secondary) }
                if url == nil { Text("No link found").foregroundStyle(.red) }
                Button("Play now") { send(.now) }.buttonStyle(.borderedProminent).frame(minHeight: 44)
                Button("Add to queue") { send(.queue) }.frame(minHeight: 44)
                Button("Open in browser") { send(.browser) }.frame(minHeight: 44)
                Toggle("Always use this", isOn: $always).font(.footnote)
            case .sending: ProgressView("Sending…")
            case .done: Label("Sent", systemImage: "checkmark.circle.fill").font(.title2).foregroundStyle(.green)
            case .repair: Text("Re-pair in the Pi TV app").foregroundStyle(.red)
            case .error(let m): VStack { Text(m).foregroundStyle(.red); Button("Retry") { send(lastMode) }; Button("Close", action: done) }
            }
        }
        .padding(24)
        .frame(maxWidth: .infinity)
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 20))
        .padding()
        .task { url = await Self.findURL(in: items); if oneTap, url != nil { send(prefs.defaultShareMode) } }
    }

    @State private var lastMode: PlayMode = .auto

    private func send(_ mode: PlayMode) {
        guard let url, let hub = prefs.hubs.first(where: { $0.id == (hubId ?? prefs.lastHubId) }) ?? prefs.hubs.first else { state = .repair; return }
        lastMode = mode
        if always { prefs.defaultShareMode = mode; oneTap = true }
        state = .sending
        Task {
            let out = await ShareService(tokens: tokens).send(url: url, mode: mode, to: hub)
            switch out {
            case .sent: state = .done; try? await Task.sleep(for: .milliseconds(700)); done()
            case .needsRepair: state = .repair
            case .unreachable: state = .error("Can't reach the TV. Is it on the same Wi-Fi?")
            case .rejected(let m): state = .error(m)
            }
        }
    }

    static func findURL(in items: [NSExtensionItem]) async -> URL? {
        for item in items {
            for provider in item.attachments ?? [] {
                if provider.hasItemConformingToTypeIdentifier(UTType.url.identifier),
                   let obj = try? await provider.loadItem(forTypeIdentifier: UTType.url.identifier), let u = obj as? URL, u.scheme?.hasPrefix("http") == true { return u }
                if provider.hasItemConformingToTypeIdentifier(UTType.plainText.identifier),
                   let obj = try? await provider.loadItem(forTypeIdentifier: UTType.plainText.identifier), let t = obj as? String, let u = ShareURL.extract(from: t) { return u }
            }
            if let t = item.attributedContentText?.string, let u = ShareURL.extract(from: t) { return u }
        }
        return nil
    }
}
