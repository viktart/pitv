package tv.pitv.app.media

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import tv.pitv.app.Link
import tv.pitv.core.PlaybackItem
import tv.pitv.core.PlaybackState

class NowPlayingTest {
    private fun state(
        status: String = "playing",
        paused: Boolean = false,
        title: String? = "A film",
        position: Double? = 12.5,
        duration: Double? = 600.0,
        live: Boolean = false,
        thumbnail: String? = "http://hub/thumb.jpg",
    ) = PlaybackState(
        status = status,
        item = PlaybackItem("1", "https://example.com/v", title, thumbnail),
        position = position,
        duration = duration,
        paused = paused,
        live = live,
    )

    @Test fun `nothing loaded means no notification content`() {
        assertNull(PlaybackState(status = "idle").toNowPlaying("TV"))
        assertNull(state(status = "error").toNowPlaying("TV"))
        assertNull((null as PlaybackState?).toNowPlaying("TV"))
    }

    @Test fun `playing maps title, position and length`() {
        val n = state().toNowPlaying("Living room")!!
        assertEquals("A film", n.title)
        assertEquals("Living room", n.hubName)
        assertEquals(NowPlaying.Status.Playing, n.status)
        assertTrue(n.playing)
        assertEquals(12_500L, n.positionMs)
        assertEquals(600_000L, n.durationMs)
        assertTrue(n.seekable)
        assertEquals("http://hub/thumb.jpg", n.thumbnailUrl)
    }

    @Test fun `paused and loading are not playing`() {
        assertEquals(NowPlaying.Status.Paused, state(status = "paused", paused = true).toNowPlaying("TV")!!.status)
        assertEquals(NowPlaying.Status.Paused, state(paused = true).toNowPlaying("TV")!!.status)
        assertEquals(NowPlaying.Status.Loading, state(status = "loading", position = null, duration = null).toNowPlaying("TV")!!.status)
        assertFalse(state(paused = true).toNowPlaying("TV")!!.playing)
    }

    @Test fun `a missing title falls back to the link, then to the app name`() {
        assertEquals("https://example.com/v", state(title = null).toNowPlaying("TV")!!.title)
        assertEquals("https://example.com/v", state(title = "   ").toNowPlaying("TV")!!.title)
        assertEquals("Pi TV", PlaybackState(status = "playing").toNowPlaying("TV")!!.title)
    }

    @Test fun `live streams and unknown lengths are not seekable`() {
        assertFalse(state(live = true).toNowPlaying("TV")!!.seekable)
        assertFalse(state(duration = null).toNowPlaying("TV")!!.seekable)
        assertFalse(state(duration = 0.0).toNowPlaying("TV")!!.seekable)
    }

    @Test fun `the notification needs the setting, a connection and something loaded`() {
        val playing = state()
        assertTrue(shouldShowMediaNotification(true, Link.Connected, playing))
        assertFalse(shouldShowMediaNotification(false, Link.Connected, playing))
        assertFalse(shouldShowMediaNotification(true, Link.Reconnecting, playing))
        assertFalse(shouldShowMediaNotification(true, Link.Offline, playing))
        assertFalse(shouldShowMediaNotification(true, Link.Connected, PlaybackState(status = "idle")))
        assertFalse(shouldShowMediaNotification(true, Link.Connected, null))
    }

    @Test fun `a position tick does not repost the notification but a pause or new title does`() {
        val a = state().toNowPlaying("TV")!!
        val tick = state(position = 13.5).toNowPlaying("TV")!!
        assertFalse(needsRepost(a, tick, hadArt = false, hasArt = false))
        assertTrue(needsRepost(a, state(paused = true).toNowPlaying("TV")!!, hadArt = false, hasArt = false))
        assertTrue(needsRepost(a, state(title = "Another").toNowPlaying("TV")!!, hadArt = false, hasArt = false))
        assertTrue(needsRepost(a, tick, hadArt = false, hasArt = true))
        assertTrue(needsRepost(null, a, hadArt = false, hasArt = false))
    }

    @Test fun `scrubbing clamps to the media length`() {
        assertEquals(30.0, clampSeek(30_000, 600_000), 0.0)
        assertEquals(600.0, clampSeek(900_000, 600_000), 0.0)
        assertEquals(0.0, clampSeek(-5, 600_000), 0.0)
        assertEquals(900.0, clampSeek(900_000, null), 0.0)
    }

    @Test fun `the buttons seek ten seconds`() {
        assertEquals(10, SEEK_STEP_SECONDS)
    }

    // The owner's phone showed no volume buttons (2026-12-23): they were only custom actions, behind a "next" button.
    @Test fun `volume is among the buttons that stay when the card is folded and leads the session's own`() {
        assertEquals(
            listOf("VolumeDown", "Back", "PlayPause", "Forward", "VolumeUp"),
            CardButton.entries.map { it.name },
        )
        assertEquals(listOf(CardButton.VolumeDown, CardButton.PlayPause, CardButton.VolumeUp), CardButton.compact.map { CardButton.entries[it] })
        assertEquals(listOf(CardButton.VolumeDown, CardButton.VolumeUp), CardButton.session.take(2))
    }
}
