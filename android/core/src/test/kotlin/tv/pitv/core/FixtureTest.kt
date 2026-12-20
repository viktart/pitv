package tv.pitv.core

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class FixtureTest {
    private val dir = File("../../protocol/fixtures").canonicalFile
    private val index = Json.parseToJsonElement(File(dir, "index.json").readText()).jsonObject["fixtures"]!!.jsonObject

    private fun strip(e: kotlinx.serialization.json.JsonElement): kotlinx.serialization.json.JsonElement =
        when (e) {
            is JsonObject -> JsonObject(e.filterValues { it !is JsonNull }.mapValues { strip(it.value) })
            is kotlinx.serialization.json.JsonArray -> kotlinx.serialization.json.JsonArray(e.map { strip(it) })
            else -> e
        }

    @Test fun everyFixtureDecodesByKind() {
        assertEquals(dir.listFiles { f -> f.name.endsWith(".json") && f.name != "index.json" }!!.size, index.size)
        for ((file, meta) in index) {
            val text = File(dir, file).readText()
            val kind = meta.jsonObject["kind"]!!.jsonPrimitive.content
            val lenient = file.contains("unknown_fields")

            fun <T> roundTrip(s: kotlinx.serialization.KSerializer<T>) {
                val v = PitvJson.decodeFromString(s, text)
                if (!lenient) {
                    val again = PitvJson.parseToJsonElement(PitvJson.encodeToString(s, v))
                    assertEquals("$file round trip", strip(Json.parseToJsonElement(text)), strip(again))
                }
            }
            when (kind) {
                "http.info" -> roundTrip(HubInfo.serializer())
                "http.pair_start.request" -> roundTrip(PairStartRequest.serializer())
                "http.pair_start.response" -> roundTrip(PairStartResponse.serializer())
                "http.pair_confirm.request" -> roundTrip(PairConfirmRequest.serializer())
                "http.pair_confirm.response" -> roundTrip(PairConfirmResponse.serializer())
                "http.play.request" -> roundTrip(PlayRequest.serializer())
                "http.play.response" -> roundTrip(PlayResponse.serializer())
                "http.play_options" -> roundTrip(PlayOptions.serializer())
                "http.apps.response" -> roundTrip(AppsResponse.serializer())
                "http.actions.response" -> roundTrip(ActionsResponse.serializer())
                "http.devices.response" -> roundTrip(DevicesResponse.serializer())
                "http.bluetooth" -> roundTrip(BluetoothState.serializer())
                "http.system_status" -> roundTrip(SystemStatus.serializer())
                "http.error" -> roundTrip(ApiErrorEnvelope.serializer())
                "ws.hello" -> assertTrue(file, ServerMessage.parse(text) is ServerMessage.HelloMsg)
                "ws.evt" -> {
                    val m = ServerMessage.parse(text)
                    assertTrue("$file -> $m", m is ServerMessage.Event && m.event !is HubEvent.Unknown)
                }
                "ws.ack" -> assertTrue(ServerMessage.parse(text) is ServerMessage.AckMsg)
                "ws.pong" -> assertTrue(ServerMessage.parse(text) is ServerMessage.PongMsg)
                "ws.client.ping", "ws.client.cmd", "ws.client.pointer" -> {
                    val want = strip(Json.parseToJsonElement(text))
                    val msg = clientFrom(want.jsonObject)
                    assertEquals("$file", want, strip(Json.parseToJsonElement(msg.toJson())))
                }
                else -> error("unhandled kind $kind in $file")
            }
        }
    }

    private fun clientFrom(o: JsonObject): ClientMessage {
        fun s(k: String) = o[k]!!.jsonPrimitive.content

        fun d(k: String) = o[k]!!.jsonPrimitive.content.toDouble()
        return when (s("t")) {
            "ping" -> ClientMessage.Ping(s("ts").toLong())
            "cmd" -> ClientMessage.Cmd(s("id").toInt(), s("cmd"), o["args"]?.jsonObject ?: JsonObject(emptyMap()))
            "m" -> ClientMessage.Move(d("dx"), d("dy"))
            "s" -> ClientMessage.Scroll(d("dx"), d("dy"))
            "b" -> ClientMessage.Button(MouseButton.entries.first { it.wire == s("b") }, ButtonAction.entries.first { it.wire == s("a") })
            else -> error("unknown client t")
        }
    }
}
