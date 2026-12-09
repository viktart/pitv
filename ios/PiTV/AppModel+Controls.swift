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
}
