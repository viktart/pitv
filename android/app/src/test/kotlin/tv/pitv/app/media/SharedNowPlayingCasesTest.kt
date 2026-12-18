package tv.pitv.app.media

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.double
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import tv.pitv.core.PlaybackItem
import tv.pitv.core.PlaybackState
import java.io.File

/** The same table as `LiveActivityContentTests` in PiTVKit: `protocol/now-playing-cases.json` (E10-S13). */
class SharedNowPlayingCasesTest {
    @Test fun whatTheLockScreenShowsFollowsTheSharedTable() {
        val cases = Json.parseToJsonElement(File("../../protocol/now-playing-cases.json").readText()).jsonObject["cases"]!!.jsonArray
        for (c in cases.map { it.jsonObject }) {
            val name = c["name"]!!.jsonPrimitive.content
            val p = c["playback"]!!.jsonObject

            fun str(k: String) = p[k]?.takeIf { it !is JsonNull }?.jsonPrimitive?.content

            fun num(k: String) = p[k]?.takeIf { it !is JsonNull }?.jsonPrimitive?.double
            val state =
                PlaybackState(
                    status = str("status")!!,
                    item = str("url")?.let { PlaybackItem("q1", it, str("title")) },
                    position = num("position"),
                    duration = num("duration"),
                    paused = p["paused"]!!.jsonPrimitive.boolean,
                    speed = num("speed")!!,
                    live = p["live"]!!.jsonPrimitive.boolean,
                )
            val got = state.toNowPlaying("Pi TV")
            val e = c["expect"]
            if (e == null || e is JsonNull) {
                assertNull(name, got)
                continue
            }
            val x = e.jsonObject
            got!!
            assertEquals(name, x["title"]!!.jsonPrimitive.content, got.title)
            assertEquals(name, x["live"]!!.jsonPrimitive.boolean, got.live)
            assertEquals(name, x["paused"]!!.jsonPrimitive.boolean, got.status == NowPlaying.Status.Paused)
            assertEquals(name, x["speed"]!!.jsonPrimitive.double, got.speed.toDouble(), 0.001)
            val elapsed = x["elapsed"]?.takeIf { it !is JsonNull }?.jsonPrimitive?.double
            if (elapsed != null) assertEquals(name, elapsed * 1000, got.positionMs.toDouble(), 1.0)
            val duration = x["duration"]?.takeIf { it !is JsonNull }?.jsonPrimitive?.double
            assertEquals(name, duration?.times(1000)?.toLong(), got.durationMs)
        }
    }
}
