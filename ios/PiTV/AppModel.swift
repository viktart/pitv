import Foundation
import Observation
import PiTVKit

enum PairingStage: Equatable {
    case idle
    case entering(pairingId: String, expiresIn: Int)
    case invalid(attemptsLeft: Int?)
    case expired
    case locked(seconds: Int)
    case failed(String)
}

enum Interpolation {
    /// Position to show now: the last reported position plus elapsed time while actually playing, clamped to the duration.
    static func position(reported: Double?, stamp: Date, now: Date, speed: Double, playing: Bool, duration: Double?) -> Double {
        let base = reported ?? 0
        guard playing else { return base }
        let p = base + max(0, now.timeIntervalSince(stamp)) * speed
        return duration.map { min(p, $0) } ?? p
    }
}

@MainActor
@Observable
final class AppModel {
    private(set) var hubs: [HubRecord]
    private(set) var current: HubRecord?
    private(set) var connection: ConnectionState = .offline
    private(set) var hubState: HubState? {
        didSet {
            playbackStamp = Date()
            LiveActivityController.shared.sync(hubState?.playback, hubName: current?.name ?? "Pi TV")
        }
    }
    private(set) var playbackStamp = Date()
    private(set) var discovered: [DiscoveredHub] = []
    private(set) var pairing: PairingStage = .idle
    private(set) var apps: [AppTile] = []
    private(set) var actions: [QuickAction] = []
    private(set) var lastToast: String?
    private(set) var actionOutput: ActionFinished?
    private(set) var runningActions: Set<String> = []
    /// True once the hub has been unreachable long enough that the UI should say so (a normal connect at launch doesn't count).
    private(set) var offlineNoticeVisible = false
    var revokedNotice = false
    /// Set when this app and the hub do not speak the same protocol: the app then shows what to update instead of the remote.
    private(set) var incompatible: Compatibility?
    /// The target of a scrub from the touch surface (E10-S11): the Now Playing scrubber follows it.
    private(set) var scrubTarget: Double?
    /// The last Bluetooth list and sound settings the hub sent (E16); nil until this phone has asked.
    var bluetooth: BluetoothState?
    var audioSettings: AudioSettings?
    /// The hub sends Apple push for the lock-screen card (E10-S14), per its hello.
    private(set) var hubPushEnabled = false
    @ObservationIgnored private(set) lazy var pushRegistrar = PushRegistrar(environment: PushBuild.environment) { [weak self] cmd, args in
        guard let self else { return false }
        if case .success = await self.send(cmd, args) { return true }
        return false
    }

    private let tokens: TokenStore
    private let prefs: PrefsStore
    private var client: HubClient?
    private var tasks: [Task<Void, Never>] = []
    private let discovery = HubDiscovery()
    private var typingTail: Task<Void, Never>?
    private var offlineNoticeTask: Task<Void, Never>?

    init(tokens: TokenStore? = nil, prefs: PrefsStore? = nil) {
        let info = Bundle.main.infoDictionary
        let group = info?["PiTVKeychainGroup"] as? String
        self.tokens = tokens ?? KeychainTokenStore(accessGroup: group.flatMap { $0.hasPrefix("$") ? nil : $0 })
        self.prefs = prefs ?? PrefsStore(suite: info?["PiTVAppGroup"] as? String)
        self.hubs = self.prefs.hubs
        self.current = self.prefs.lastHubId.flatMap { id in self.prefs.hubs.first { $0.id == id } }
    }

    var isPaired: Bool { current.flatMap { tokens.token(hubId: $0.id) } != nil }

    // MARK: discovery

    func startDiscovery() {
        tasks.append(Task { [weak self] in
            guard let stream = self?.discovery.hubs() else { return }
            for await list in stream { self?.discovered = list }
        })
    }

    func addManual(_ text: String) async throws {
        let hub = try await HubListing.probe(text)
        discovered = HubListing.dedupe(discovered + [hub])
    }

    // MARK: pairing

    private var pairingHub: DiscoveredHub?
    private var pairingFingerprint: String?

    func beginPairing(with hub: DiscoveredHub, deviceName: String) async {
        pairingHub = hub
        pairingFingerprint = nil
        var http = HubHTTP(base: URL(string: "http://\(hub.host):\(hub.port)")!)
        do {
            let info: HubInfo
            do { info = try await http.info() } catch {
                // A hub with hub.tls enabled does not answer plain http: probe it with trust-on-first-use and pin what it presents.
                let probe = try await TLSProbe.probe(host: hub.host, port: hub.port)
                info = probe.info
                pairingFingerprint = probe.presentedFingerprint
                http = HubHTTP(base: URL(string: "https://\(hub.host):\(hub.port)")!, fetch: HubHTTP.pinned(probe.presentedFingerprint))
            }
            let verdict = Compatibility.check(info)
            guard verdict == .ok else { incompatible = verdict; pairing = .idle; return }
            let r = try await http.pairStart(PairStartRequest(deviceName: deviceName, platform: "ios"))
            pairing = .entering(pairingId: r.pairingId, expiresIn: r.expiresIn)
        } catch { pairing = .failed(Self.describe(error)) }
    }

    func confirmPairing(code: String) async {
        guard case .entering(let pid, _) = pairing, let hub = pairingHub else { return }
        let http = pairingFingerprint.map { HubHTTP(base: URL(string: "https://\(hub.host):\(hub.port)")!, fetch: HubHTTP.pinned($0)) }
            ?? HubHTTP(base: URL(string: "http://\(hub.host):\(hub.port)")!)
        do {
            let r = try await http.pairConfirm(PairConfirmRequest(pairingId: pid, code: code))
            let token = try r.requireToken()
            let record = HubRecord(id: r.hub.id, name: r.hub.name, host: hub.host, port: hub.port, tlsFingerprint: pairingFingerprint)
            try tokens.saveToken(token, hubId: record.id)
            prefs.upsert(record); prefs.lastHubId = record.id
            hubs = prefs.hubs; current = record; pairing = .idle
            connect()
        } catch let HubClientError.hub(e) {
            switch e.code {
            case "invalid_code": pairing = .invalid(attemptsLeft: e.details?["attempts_left"]?.intValue)
            case "expired": pairing = .expired
            case "locked": pairing = .locked(seconds: e.details?["retry_after_s"]?.intValue ?? 60)  // docs/api-protocol.md: retry_after_s
            default: pairing = .failed(e.message)
            }
        } catch { pairing = .failed(Self.describe(error)) }
    }

    func cancelPairing() { pairing = .idle; pairingHub = nil }

    // MARK: connection

    func connect() {
        disconnect()
        guard let hub = current, let token = tokens.token(hubId: hub.id) else { return }
        let c = HubClient(url: hub.wsURL, token: token, transport: URLSessionTransport(pinnedFingerprint: hub.tlsFingerprint))
        client = c
        checkCompatibility(hub)
        tasks.append(Task { [weak self] in
            for await s in await c.states() {
                self?.connectionChanged(s)
                if s == .connected {
                    self?.checkCompatibility(hub)
                    let hello = await c.hello
                    self?.hubState = hello?.state
                    self?.hubPushEnabled = hello?.push?.enabled ?? false
                    await self?.updatePush(reconnected: true)
                    await self?.refreshLists()
                }
                if s == .revoked { self?.handleRevoked() }
            }
        })
        tasks.append(Task { [weak self] in
            for await e in await c.events() { self?.apply(e) }
        })
        Task { await c.start() }
    }

    /// While the hub is unreachable the client flips between connecting and reconnecting every few hundred ms, so the
    /// notice is timed from the first non-connected state, not restarted by each flip.
    private func connectionChanged(_ s: ConnectionState) {
        connection = s
        if s == .connected || s == .revoked {
            offlineNoticeTask?.cancel(); offlineNoticeTask = nil
            offlineNoticeVisible = false
        } else if offlineNoticeTask == nil && !offlineNoticeVisible {
            offlineNoticeTask = Task { [weak self] in
                try? await Task.sleep(for: .milliseconds(1200))
                guard !Task.isCancelled else { return }
                self?.offlineNoticeVisible = true
                self?.offlineNoticeTask = nil
            }
        }
    }

    /// The hub may have been updated since pairing, so it is asked again on every connection (E09-S04).
    private func checkCompatibility(_ hub: HubRecord) {
        let http = HubHTTP(base: hub.httpBase, fetch: HubHTTP.pinned(hub.tlsFingerprint))
        tasks.append(Task { [weak self] in
            guard let info = try? await http.info() else { return }  // unreachable: the connection state already says so
            let verdict = Compatibility.check(info)
            guard let self, verdict != .ok, self.current?.id == hub.id else { return }
            self.disconnect()
            self.incompatible = verdict
        })
    }

    /// "Try again" on the update screen.
    func retryCompatibility() {
        incompatible = nil
        connect()
    }

    func disconnect() {
        tasks.forEach { $0.cancel() }; tasks = []
        let c = client; client = nil
        Task { await c?.stop() }
        connection = .offline
        offlineNoticeTask?.cancel(); offlineNoticeTask = nil
        offlineNoticeVisible = false
    }

    private func handleRevoked() {
        if let hub = current { tokens.deleteToken(hubId: hub.id) }
        revokedNotice = true
        disconnect()
    }

    private func apply(_ e: HubEvent) {
        if case .bluetooth(let b) = e { bluetooth = b }
        if case .audioSettings(let a) = e { audioSettings = a }
        guard var s = hubState else { return }
        switch e {
        case .playback(let p): s.playback = p
        case .volume(let v): s.volume = v
        case .foreground(let f):
            s.foreground = f
            // The hub only sends apps_changed when apps.yaml changes, so running indicators follow focus changes instead.
            Task { await refreshLists() }
        case .tv(let t): s.tv = t
        case .mirroring(let m): s.mirroring = m
        case .appsChanged: Task { await refreshLists() }
        case .actionsChanged: Task { await refreshLists() }
        case .toast(let t): lastToast = t.message
        case .actionFinished(let f):
            runningActions.remove(f.id)
            if let a = actions.first(where: { $0.id == f.id }) {
                if a.output == "sheet" { actionOutput = f } else if a.output == "toast" { lastToast = f.exitCode == 0 ? (a.title + ": done") : (a.title + ": failed") }
            }
        default: break
        }
        hubState = s
    }

    var defaultShareMode: PlayMode {
        get { prefs.defaultShareMode }
        set { prefs.defaultShareMode = newValue }
    }

    /// Makes another paired hub current and reconnects to it.
    func select(hub: HubRecord) {
        guard hub.id != current?.id else { return }
        prefs.lastHubId = hub.id
        incompatible = nil
        current = hub; hubState = nil; apps = []; actions = []
        connect()
    }

    func forgetCurrentHub() {
        guard let hub = current else { return }
        tokens.deleteToken(hubId: hub.id); prefs.remove(hubId: hub.id)
        hubs = prefs.hubs; current = nil; hubState = nil; incompatible = nil
        disconnect()
    }

    func sendCommand(_ cmd: String, _ args: JSONValue = .object([:])) async -> Result<Ack, Error> { await send(cmd, args) }

    func showToast(_ message: String) { lastToast = message }
    func clearToast() { lastToast = nil }
    func clearActionOutput() { actionOutput = nil }

    var http: HubHTTP? {
        guard let hub = current, let token = tokens.token(hubId: hub.id) else { return nil }
        return HubHTTP(base: hub.httpBase, token: token, fetch: HubHTTP.pinned(hub.tlsFingerprint))
    }

    func refreshLists() async {
        guard let http else { return }
        if let a = try? await http.apps() { apps = a }
        if let a = try? await http.actions() { actions = a }
    }

    // MARK: commands used by the screens

    func key(_ name: String) { Task { _ = await send("key", .object(["key": .string(name)])) } }
    func combo(_ combo: String) { Task { _ = await send("key", .object(["combo": .string(combo)])) } }
    func nav(_ to: String) { Task { _ = await send("nav", .object(["to": .string(to)])) } }
    func playback(_ op: String, _ value: Double? = nil) {
        var args: [String: JSONValue] = ["op": .string(op)]
        if let value { args["value"] = .number(value) }
        Task { _ = await send("playback", .object(args)) }
    }
    /// A control of the YouTube app's video (E13-S12): "next", "previous", "subtitles", or "speed_step" with "down" or "up".
    /// The hub can refuse it, so its answer is shown.
    func appControl(_ op: String, _ value: String? = nil) {
        var args: [String: JSONValue] = ["op": .string(op)]
        if let value { args["value"] = .string(value) }
        report("playback", .object(args))
    }
    /// Choose a subtitle, audio or quality entry (`id` nil turns subtitles off), or stretch a page video over the browser
    /// window. Both can be refused by the player, so the hub's answer is shown.
    func selectTrack(_ kind: TrackMenu.Kind, _ id: String?) {
        report("playback", .object(["op": "select_track", "value": .object(["kind": .string(kind.rawValue), "id": id.map(JSONValue.string) ?? .null])]))
    }

    /// Full screen for a video in a web page: it covers the browser window, and the window covers the TV.
    func setFill(_ on: Bool) { report("playback", .object(["op": "fill", "value": .bool(on)])) }

    /// Change some of the subtitle settings (only the fields given), or `["reset": true]`.
    func setSubtitleStyle(_ value: [String: JSONValue]) {
        report("playback", .object(["op": "subtitle_style", "value": .object(value)]))
    }

    /// The name of what is in front on the TV and can be closed.
    var closableTitle: String? { isConnected ? TVContext.closableTitle(foreground: hubState?.foreground, apps: apps) : nil }

    /// Close whatever is in front on the TV.
    func closeFront() {
        Task {
            if case .failure(let e) = await send("close_app", .object([:])) { lastToast = Self.describe(e) }
            await refreshLists()
        }
    }

    private func report(_ cmd: String, _ args: JSONValue) {
        Task { if case .failure(let e) = await send(cmd, args) { lastToast = Self.describe(e) } }
    }

    /// How this phone reaches the TV (FR-CTRL-10). iPhones have no infrared, so it is HDMI-CEC or nothing.
    var tvControl: TvControl.Method {
        TvControl.method(cecAvailable: hubState?.tv.cecAvailable, hasEmitter: false, hasIrSet: false)
    }

    /// True while the touch surface scrubs: mpv in front with a seekable video (E10-S11).
    var touchScrubs: Bool { TouchRules.scrubs(foregroundApp: hubState?.foreground.app, playback: hubState?.playback) }

    func scrub(_ phase: String, position: Double? = nil) {
        scrubTarget = (phase == "begin" || phase == "move") ? position : nil
        var value: [String: JSONValue] = ["phase": .string(phase)]
        if let position { value["position"] = .number(position) }
        Task { _ = await send("playback", .object(["op": .string("scrub"), "value": .object(value)])) }
    }

    func volume(_ op: String, _ value: Int? = nil) {
        var args: [String: JSONValue] = ["op": .string(op)]
        if let value { args["value"] = .number(Double(value)) }
        Task { _ = await send("volume", .object(args)) }
    }
    func launch(_ id: String) { Task { _ = await send("launch", .object(["app": .string(id)])); await refreshLists() } }
    func closeApp(_ id: String) { Task { _ = await send("close_app", .object(["app": .string(id)])); await refreshLists() } }
    func typeText(_ text: String) { Task { _ = await send("text", .object(["text": .string(text)])) } }

    /// Live typing: Backspaces then text, strictly in order (each step waits for the previous ack) and paced
    /// under the hub's 50 commands/s limit.
    func typeEdit(_ edit: LiveTyping.Edit) {
        guard !edit.isEmpty else { return }
        let previous = typingTail
        typingTail = Task { [weak self] in
            await previous?.value
            guard let self else { return }
            for i in 0..<edit.backspaces {
                _ = await self.send("key", .object(["key": "backspace"]))
                if edit.backspaces > 5, i < edit.backspaces - 1 { try? await Task.sleep(for: .milliseconds(22)) }
            }
            for part in LiveTyping.chunks(edit.text) { _ = await self.send("text", .object(["text": .string(part)])) }
        }
    }
    func queueRemove(_ id: String) { Task { _ = await send("queue", .object(["op": "remove", "item_id": .string(id)])) } }
    func queueClear() { Task { _ = await send("queue", .object(["op": "clear"])) } }

    func run(_ action: QuickAction, confirmed: Bool = false) {
        runningActions.insert(action.id)
        Task {
            if case .failure(let e) = await send("action", .object(["id": .string(action.id), "confirm": .bool(confirmed)])) {
                runningActions.remove(action.id)
                lastToast = Self.describe(e)
            }
        }
    }

    func movePointer(dx: Double, dy: Double) { Task { await client?.movePointer(dx: dx, dy: dy) } }
    func scrollPointer(dx: Double, dy: Double) { Task { await client?.scrollPointer(dx: dx, dy: dy) } }
    func button(_ b: MouseButton, _ a: ButtonAction) { Task { await client?.button(b, a) } }

    func send(_ cmd: String, _ args: JSONValue = .object([:]), timeout: Duration? = nil) async -> Result<Ack, Error> {
        guard let client else { return .failure(HubClientError.disconnected) }
        do { return .success(try await client.send(cmd, args, timeout: timeout)) } catch { return .failure(error) }
    }

    static func describe(_ error: Error) -> String {
        if case HubClientError.hub(let e) = error { return e.message }
        if case PairingError.missingToken = error { return "The hub did not send a pairing token. Update the app or the hub." }
        return "Could not reach the hub. Check Wi-Fi and Local Network permission."
    }
}
