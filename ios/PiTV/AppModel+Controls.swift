import Foundation
import PiTVKit

/// An audio output the Pi can play through (`audio_output list`).
struct AudioSink: Identifiable, Equatable {
    let id: String
    let name: String
    let isDefault: Bool
}

/// Commands and derived state shared by all layouts.
extension AppModel {
    var isConnected: Bool { connection == .connected }

    var playback: PlaybackState? { hubState?.playback }
    /// Something is loaded in the player (loading, playing or paused), as opposed to idle or errored.
    var hasMedia: Bool {
        guard let s = playback?.status else { return false }
        return s == "playing" || s == "paused" || s == "loading"
    }
    var isPlaying: Bool { playback.map { $0.status == "playing" && !$0.paused } ?? false }

    /// The video of the YouTube app in front (E13-S12).
    var appVideo: PlaybackState? { hasMedia && playback?.isApp == true ? playback : nil }
    /// The layouts keep the strip's place while the YouTube app is in front, with or without a video, so that the D-pad does
    /// not move when one starts. "youtube" is the id of the one app the hub ships that has a video to show.
    var showsAppStrip: Bool { appVideo != nil || hubState?.foreground.app == "youtube" }

    func play(url: URL, mode: PlayMode = .now) {
        Task {
            let r = await send("play", .object(["url": .string(url.absoluteString), "mode": .string(mode.rawValue), "source": "app-ios"]))
            if case .failure(let e) = r { showToast(Self.describe(e)) }
        }
    }

    /// The play/pause control: the player when media is loaded, else the media key (YouTube in a browser, etc.).
    func togglePlayPause() {
        if hasMedia { playback("toggle") } else { key("playpause") }
    }

    /// Position to display at `date`: the hub reports once a second, in between we advance it ourselves.
    func displayPosition(at date: Date) -> Double? {
        guard let pb = playback, pb.duration != nil || pb.position != nil else { return nil }
        return Interpolation.position(reported: pb.position, stamp: playbackStamp, now: date, speed: pb.speed, playing: isPlaying, duration: pb.duration)
    }

    func setVolume(_ level: Int) { volume("set", max(0, min(100, level))) }
    func next() { playback("next") }
    func speed(_ value: Double) { playback("speed", value) }

    func tv(_ op: String) { Task { _ = await send("tv", .object(["op": .string(op)])) } }
    var tvIsOn: Bool { hubState?.tv.power == "on" }
    func toggleTV() { tv(tvIsOn ? "standby" : "wake") }
    func setAirPlay(_ on: Bool) { Task { _ = await send("mirror", .object(["op": .string(on ? "airplay_enable" : "airplay_disable")])) } }
    func system(_ op: String) { Task { _ = await send("system", .object(["op": .string(op), "confirm": true])) } }

    func loadSinks() async -> [AudioSink] {
        guard case .success(let ack) = await send("audio_output", .object(["op": "list"])), case .array(let a)? = ack.result?["sinks"] else { return [] }
        return a.compactMap { s in
            guard let id = s["id"]?.stringValue else { return nil }
            return AudioSink(id: id, name: s["name"]?.stringValue ?? id, isDefault: s["default"]?.boolValue == true)
        }
    }

    func setSink(_ id: String) async { _ = await send("audio_output", .object(["op": "set", "sink_id": .string(id)])) }

    // MARK: Bluetooth and sound settings (E16)

    /// Runs a Bluetooth command and keeps the answer (the new list). Returns a sentence for the user when it failed.
    @discardableResult
    func bluetoothCall(_ op: String, _ address: String? = nil) async -> String? {
        var args: [String: JSONValue] = ["op": .string(op)]
        if let address { args["address"] = .string(address) }
        // Pairing and connecting can take half a minute; the default acknowledgement timeout would cut them short.
        let slow = op == "pair" || op == "connect"
        switch await send("bluetooth", .object(args), timeout: slow ? .seconds(60) : nil) {
        case .success(let ack):
            if let result = ack.result, let data = try? JSONEncoder().encode(result), let state = try? JSONDecoder().decode(BluetoothState.self, from: data) {
                bluetooth = state
            }
            return nil
        case .failure(let error):
            await refreshBluetooth()
            return Self.describe(error)
        }
    }

    func refreshBluetooth() async { _ = await bluetoothCall("list") }

    /// `op: get`, or `set` with fields; the answer is the settings as they are now.
    @discardableResult
    func audioSettingsCall(_ fields: [String: JSONValue] = [:]) async -> String? {
        var args = fields
        if args["op"] == nil { args["op"] = .string("get") }
        switch await send("audio_settings", .object(args)) {
        case .success(let ack):
            if let result = ack.result, let data = try? JSONEncoder().encode(result), let value = try? JSONDecoder().decode(AudioSettings.self, from: data) {
                audioSettings = value
            }
            return nil
        case .failure(let error): return Self.describe(error)
        }
    }
}
