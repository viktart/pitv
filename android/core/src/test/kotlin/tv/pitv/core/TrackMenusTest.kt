package tv.pitv.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class TrackMenusTest {
    private fun playback(fixture: String): PlaybackState {
        val text = File("../../protocol/fixtures", fixture).canonicalFile.readText()
        val message = ServerMessage.parse(text) as ServerMessage.Event
        return (message.event as HubEvent.Playback).state
    }

    @Test fun aPageVideoOffersSubtitlesAudioAndQuality() {
        val state = playback("evt_playback_page.json")
        assertTrue(state.isPage)
        assertEquals("films.example.com", state.page?.topHost)
        val menus = TrackMenus.make(state)
        assertEquals(listOf("Subtitles", "Audio", "Quality"), menus.map { it.kind.title })
        assertEquals(listOf("Off", "English SDH", "English full", "Polski pełne", "Deutsch", "Français"), menus[0].entries.map { it.label })
        assertEquals(listOf("1:English full"), menus[0].entries.filter { it.selected }.map { it.id })
        assertNull(menus[0].entries[0].id)
        assertEquals("720p", menus[2].entries.first { it.selected }.label)
    }

    @Test fun mpvHasTheSameMenusWithoutQuality() {
        val state = playback("evt_playback_mpv_tracks.json")
        assertFalse(state.isPage)
        assertEquals(listOf(TrackMenu.Kind.Subtitles, TrackMenu.Kind.Audio), TrackMenus.make(state).map { it.kind })
    }

    @Test fun aPlainVideoAndAnOlderHubHaveNoMenus() {
        assertTrue(TrackMenus.make(playback("evt_playback_page_minimal.json")).isEmpty())
        val older = playback("evt_playback_playing.json")
        assertNull(older.player)
        assertFalse(older.isPage)
        assertTrue(TrackMenus.make(older).isEmpty())
        assertTrue(TrackMenus.make(null).isEmpty())
    }

    @Test fun offIsChosenWhenNoSubtitleIsAndOneAudioTrackIsNoChoice() {
        val tracks = Tracks(subtitles = listOf(Track("0", "English")), audio = listOf(Track("1", "en", selected = true)), quality = emptyList())
        val menus = TrackMenus.make(PlaybackState(status = "playing", tracks = tracks))
        assertEquals(listOf(TrackMenu.Kind.Subtitles), menus.map { it.kind })
        assertEquals(listOf(true, false), menus[0].entries.map { it.selected })
    }

    @Test fun aSeriesGetsSeasonAndEpisodeMenusAheadOfTheOthers() {
        val state = playback("evt_playback_page_series.json")
        assertEquals(listOf("Season", "Episode", "Subtitles", "Audio", "Quality"), TrackMenus.make(state).map { it.kind.title })
        assertEquals(SubtitleStyle(size = 150, lift = 2, background = "off", yellow = true, delay = -0.5), state.subtitleStyle)
    }

    @Test fun subtitleStepsStayInsideWhatTheHubAccepts() {
        val style = SubtitleStyle(size = 250, delay = 0.5)
        assertEquals(listOf(250, 225, 0), listOf(style.steppedSize(1), style.steppedSize(-1), style.steppedLift(-1)))
        assertEquals(-0.5, style.steppedDelay(-2), 0.0)
        assertEquals(listOf("+0.5 s", "0 s"), listOf(style.delayText, SubtitleStyle().delayText))
    }
}
