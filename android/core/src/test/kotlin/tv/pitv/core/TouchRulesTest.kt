package tv.pitv.core

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.double
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** The same table runs in Swift (PiTVKit), the web client and the hub tests: `protocol/touch-surface-cases.json`. */
class TouchRulesTest {
    private val cases = PitvJson.parseToJsonElement(File("../../protocol/touch-surface-cases.json").readText()).jsonObject

    private fun list(key: String): List<JsonObject> = cases[key]!!.jsonArray.map { it.jsonObject }

    private fun JsonObject.num(k: String): Double = this[k]!!.jsonPrimitive.double

    private fun JsonObject.str(k: String): String = this[k]!!.jsonPrimitive.content

    private fun JsonObject.numOrNull(k: String): Double? = (this[k] as? JsonPrimitive)?.takeIf { it !is JsonNull }?.double

    @Test fun zones() {
        for (c in list("zone")) {
            assertEquals("x=${c.num("x")}", c.str("zone").uppercase(), TouchRules.zone(c.num("x"), c.num("width")).name)
        }
    }

    @Test fun gainCurve() {
        for (c in list("gain")) assertEquals(c.num("gain"), TouchRules.gain(c.num("v"), c.num("duration")), 0.0001)
    }

    @Test fun theSurfaceScrubsOnlyForSeekableVideoInMpv() {
        for (c in list("scrubs")) {
            val p = PlaybackState(status = c.str("status"), duration = c.numOrNull("duration"), live = c["live"]!!.jsonPrimitive.boolean)
            assertEquals("$c", c["scrubs"]!!.jsonPrimitive.boolean, TouchRules.scrubs(c.str("app"), p))
        }
        assertTrue(!TouchRules.scrubs("mpv", null))
    }

    private fun check(
        actions: List<TouchRules.Action>,
        expected: JsonArray,
        name: String,
    ) {
        assertEquals("$name: $actions", expected.size, actions.size)
        for ((a, ej) in actions.zip(expected)) {
            val e = ej.jsonObject
            when (a) {
                is TouchRules.Action.ScrubBegin -> {
                    assertEquals(name, "scrubBegin", e.str("type"))
                    assertEquals(name, e.num("position"), a.position, 0.01)
                }
                is TouchRules.Action.ScrubMove -> {
                    assertEquals(name, "scrubMove", e.str("type"))
                    assertEquals(name, e.num("position"), a.position, 0.01)
                    assertEquals(name, e.num("delta"), a.delta, 0.01)
                }
                is TouchRules.Action.ScrubEnd -> {
                    assertEquals(name, "scrubEnd", e.str("type"))
                    assertEquals(name, e.num("position"), a.position, 0.01)
                }
                TouchRules.Action.ScrubCancel -> assertEquals(name, "scrubCancel", e.str("type"))
                is TouchRules.Action.Seek -> {
                    assertEquals(name, "seek", e.str("type"))
                    assertEquals(name, e.num("seconds"), a.seconds, 0.0)
                }
                is TouchRules.Action.Key -> {
                    assertEquals(name, "key", e.str("type"))
                    assertEquals(name, e.str("key"), a.key)
                }
            }
        }
    }

    @Test fun gestures() {
        val d = cases["defaults"]!!.jsonObject
        for (c in list("gestures")) {
            val name = c.str("name")
            val g =
                TouchRules.Gesture(
                    startX = c.num("startX"),
                    width = d.num("width"),
                    scrubbing = c["scrubbing"]!!.jsonPrimitive.boolean,
                    startPosition = d.num("position"),
                    duration = c.numOrNull("duration") ?: d.num("duration"),
                )
            for (u in c["updates"]!!.jsonArray.map { it.jsonObject }) {
                val emits: JsonElement = u["emits"] ?: JsonArray(emptyList())
                check(g.update(u.num("tx"), u.num("ty"), u.num("t")), emits.jsonArray, name)
            }
            check(g.end(c.num("endT")), c["end"]!!.jsonArray, name)
        }
    }

    @Test fun edgeTapsAddUp() {
        for (c in list("skips")) {
            val acc = TouchRules.SkipAccumulator()
            val totals = c["totals"]!!.jsonArray.map { it.jsonPrimitive.double }
            for ((tap, want) in c["taps"]!!.jsonArray.map { it.jsonObject }.zip(totals)) {
                assertEquals(c.str("name"), want, acc.add(tap.num("s"), tap.num("at")), 0.0)
            }
        }
        assertEquals("+30", TouchRules.SkipAccumulator.label(30.0))
        assertEquals("\u221220", TouchRules.SkipAccumulator.label(-20.0))
    }

    @Test fun timeText() {
        for (c in list("text")) {
            c.numOrNull("seconds")?.let { assertEquals(c.str("clock"), TouchRules.clockText(it)) }
            c.numOrNull("delta")?.let { assertEquals(c.str("text"), TouchRules.deltaText(it)) }
        }
    }
}
