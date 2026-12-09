package tv.pitv.core

import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import java.io.File

@OptIn(ExperimentalCoroutinesApi::class)
class OneShotTest {
    private val hello = File("../../protocol/fixtures/hello.json").canonicalFile.readText().replace(Regex("\\s+"), " ")

    /** Greets on connect (if [greet]) and answers every command with [ack]. */
    private class FakeConn(
        greet: String?,
        private val ack: (id: Int) -> String?,
        override var failureCode: Int? = null,
    ) : HubConnection {
        override val incoming = Channel<String>(Channel.UNLIMITED)
        val sent = mutableListOf<String>()

        init {
            greet?.let { incoming.trySend(it) }
            if (failureCode != null) incoming.close()
        }

        override fun send(text: String): Boolean {
            sent += text
            val obj = Json.parseToJsonElement(text).jsonObject
            if (obj["t"]?.jsonPrimitive?.content == "cmd") ack(obj["id"]!!.jsonPrimitive.content.toInt())?.let { incoming.trySend(it) }
            return true
        }

        override fun close() {
            incoming.close()
        }
    }

    private fun transport(c: FakeConn) = HubTransport { _, _ -> c }

    @Test fun sendsTheCommandAndReturnsTheAck() =
        runTest {
            val c = FakeConn(hello, { id -> """{"t":"ack","id":$id,"ok":true}""" })
            val ack = oneShot(transport(c), "ws://x", "tkn", "playback", buildJsonObject { put("op", "toggle") })
            assertTrue(ack.ok)
            val cmd = c.sent.map { Json.parseToJsonElement(it).jsonObject }.first { it["t"]?.jsonPrimitive?.content == "cmd" }
            assertEquals("playback", cmd["cmd"]!!.jsonPrimitive.content)
            assertEquals("toggle", cmd["args"]!!.jsonObject["op"]!!.jsonPrimitive.content)
        }

    @Test fun needsAToken() =
        runTest {
            try {
                oneShot(transport(FakeConn(hello, { null })), "ws://x", null, "nav")
                fail("expected NotPaired")
            } catch (e: OneShotException.NotPaired) {
                assertTrue(e.message!!.contains("Pair"))
            }
        }

    @Test fun givesUpWhenTheHubNeverGreets() =
        runTest {
            try {
                oneShot(transport(FakeConn(null, { null })), "ws://x", "tkn", "nav", timeoutMs = 250)
                fail("expected Unreachable")
            } catch (e: OneShotException.Unreachable) {
                assertTrue(e.message!!.contains("Wi-Fi"))
            }
        }

    @Test fun aRejectedTokenMeansRevoked() =
        runTest {
            try {
                oneShot(transport(FakeConn(null, { null }, failureCode = 401)), "ws://x", "tkn", "nav")
                fail("expected Revoked")
            } catch (_: OneShotException.Revoked) {
                // expected
            }
        }

    @Test fun hubErrorsSurfaceWithTheirMessage() =
        runTest {
            val c = FakeConn(hello, { id -> """{"t":"ack","id":$id,"ok":false,"error":{"code":"not_found","message":"Nothing is playing"}}""" })
            try {
                oneShot(transport(c), "ws://x", "tkn", "playback", buildJsonObject { put("op", "pause") })
                fail("expected Hub")
            } catch (e: OneShotException.Hub) {
                assertEquals("Nothing is playing", e.message)
            }
        }
}
