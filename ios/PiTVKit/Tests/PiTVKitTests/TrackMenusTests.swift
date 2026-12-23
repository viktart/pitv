import Foundation
import Testing
@testable import PiTVKit

private func playback(_ fixture: String) throws -> PlaybackState {
    var url = URL(fileURLWithPath: #filePath)
    for _ in 0..<5 { url.deleteLastPathComponent() }
    let data = try Data(contentsOf: url.appendingPathComponent("protocol/fixtures/\(fixture)"))
    guard case .event(.playback(let state)) = try JSONDecoder().decode(ServerMessage.self, from: data) else {
        throw HubClientError.disconnected
    }
    return state
}

@Test func aPageVideoOffersSubtitlesAudioAndQuality() throws {
    let state = try playback("evt_playback_page.json")
    #expect(state.isPage && state.page?.topHost == "films.example.com" && state.page?.fill == false)
    let menus = TrackMenus.make(state)
    #expect(menus.map(\.title) == ["Subtitles", "Audio", "Quality"])
    #expect(menus[0].entries.map(\.label) == ["Off", "English SDH", "English full", "Polski pełne", "Deutsch", "Français"])
    #expect(menus[0].entries.filter(\.selected).map(\.id) == ["1:English full"])
    #expect(menus[0].entries[0].id == nil && menus[2].entries.count == 3)
    #expect(menus[2].entries.first(where: \.selected)?.label == "720p")
}

@Test func mpvHasTheSameMenusWithoutQuality() throws {
    let state = try playback("evt_playback_mpv_tracks.json")
    #expect(!state.isPage)
    #expect(TrackMenus.make(state).map(\.kind) == [.subtitles, .audio])
}

@Test func aPlainVideoAndAnOlderHubHaveNoMenus() throws {
    #expect(TrackMenus.make(try playback("evt_playback_page_minimal.json")).isEmpty)
    let older = try playback("evt_playback_playing.json")
    #expect(older.player == nil && !older.isPage && TrackMenus.make(older).isEmpty)
    #expect(TrackMenus.make(nil).isEmpty)
}

@Test func offIsChosenWhenNoSubtitleIsAndOneAudioTrackIsNoChoice() {
    let tracks = Tracks(subtitles: [Track(id: "0", label: "English")], audio: [Track(id: "1", label: "en", selected: true)], quality: [])
    let state = PlaybackState(status: "playing", paused: false, speed: 1, live: false, queue: [], tracks: tracks)
    let menus = TrackMenus.make(state)
    #expect(menus.map(\.kind) == [.subtitles])
    #expect(menus[0].entries.map(\.selected) == [true, false])
}

@Test func aSeriesGetsSeasonAndEpisodeMenusAheadOfTheOthers() throws {
    let state = try playback("evt_playback_page_series.json")
    #expect(TrackMenus.make(state).map(\.title) == ["Season", "Episode", "Subtitles", "Audio", "Quality"])
    #expect(state.subtitleStyle == SubtitleStyle(size: 150, lift: 2, background: "off", yellow: true, delay: -0.5))
}

@Test func subtitleStepsStayInsideWhatTheHubAccepts() {
    let style = SubtitleStyle(size: 250, lift: 0, delay: 0.5)
    #expect(style.stepped(size: 1) == 250 && style.stepped(size: -1) == 225 && style.stepped(lift: -1) == 0)
    #expect(style.stepped(delay: -2) == -0.5 && style.delayText == "+0.5 s" && SubtitleStyle().delayText == "0 s")
}
