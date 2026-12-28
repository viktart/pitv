package tv.pitv.core

import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** The YouTube app's video (E13-S12). */
class AppPlayerTest {
    private fun playback(name: String): PlaybackState {
        var dir = File("").absoluteFile
        while (!File(dir, "protocol/fixtures").isDirectory) dir = dir.parentFile
        val event = PitvJson.parseToJsonElement(File(dir, "protocol/fixtures/$name").readText()).jsonObject
        return PitvJson.decodeFromJsonElement(PlaybackState.serializer(), event.getValue("data"))
    }

    @Test
    fun theAppsVideoSaysWhichControlsWork() {
        val full = playback("evt_playback_app.json")
        assertTrue(full.isApp && !full.isPage)
        assertEquals("youtube", full.appPlayer?.app)
        assertEquals("A Channel", full.appPlayer?.artist)
        assertTrue(full.appPlayer!!.offers("speed_step"))
        val minimal = playback("evt_playback_app_minimal.json")
        assertEquals(emptyList<String>(), minimal.appPlayer?.controls)
        assertNull(minimal.duration)
        assertNull(minimal.item?.thumbnail)
        val unknown = playback("evt_playback_app_unknown_control.json")
        assertTrue(unknown.appPlayer!!.offers("subtitles"))
        assertFalse(unknown.appPlayer!!.offers("next"))
    }

    @Test
    fun onlyArtworkPathsAreTheHubsPictures() {
        assertTrue(isHubPicture("/api/v1/artwork/abc"))
        for (other in listOf("https://i.example.com/a.jpg", "/api/v1/state", "//evil.example.com/x")) assertFalse(other, isHubPicture(other))
    }
}
