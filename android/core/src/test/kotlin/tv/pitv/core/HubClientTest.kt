package tv.pitv.core

import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.toList
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

@OptIn(ExperimentalCoroutinesApi::class)
class HubClientTest {
    private val fixtures = File("../../protocol/fixtures").canonicalFile

    private fun fx(n: String) = File(fixtures, n).readText().replace(Regex("\\s+"), " ")

    class FakeConn(override val incoming: Channel<String> = Channel(Channel.UNLIMITED), override var failureCode: Int? = null) : HubConnection {
        val sent = mutableListOf<String>()

        override fun send(text: String): Boolean {
            sent += text
            return true
        }

        override fun close() {
            incoming.close()
        }
    }

    class FakeTransport(val conns: MutableList<FakeConn>) : HubTransport {
        var calls = 0

        override suspend fun connect(
            url: String,
            token: String,
        ): HubConnection = conns[minOf(calls++, conns.size - 1)]
    }

    @Test fun helloMakesItConnectedAndAcksCorrelate() =
        runTest {
            val c = FakeConn()
            val client = HubClient(backgroundScope, FakeTransport(mutableListOf(c)), "ws://x", "t", ClientTiming(pingIntervalMs = 1_000_000))
            client.start()
            runCurrent()
            c.incoming.trySend(fx("hello.json"))
            runCurrent()
            assertTrue(client.state.value is ConnectionState.Connected)
            var result: Ack? = null
            backgroundScope.launch { result = client.send("key", buildJsonObject { put("name", "up") }) }
            runCurrent()
            val sent = Json.parseToJsonElement(c.sent.last { it.contains("\"cmd\"") }).jsonObject
            assertEquals("key", sent["cmd"]!!.jsonPrimitive.content)
            c.incoming.trySend("""{"t":"ack","id":${sent["id"]!!.jsonPrimitive.content},"ok":true}""")
            runCurrent()
            assertEquals(true, result?.ok)
        }

    @Test fun errorAckThrows() =
        runTest {
            val c = FakeConn()
            val client = HubClient(backgroundScope, FakeTransport(mutableListOf(c)), "ws://x", "t", ClientTiming(pingIntervalMs = 1_000_000))
            client.start()
            runCurrent()
            c.incoming.trySend(fx("hello.json"))
            runCurrent()
            var err: Throwable? = null
            backgroundScope.launch {
                try {
                    client.send("play")
                } catch (e: Throwable) {
                    err = e
                }
            }
            runCurrent()
            c.incoming.trySend("""{"t":"ack","id":1,"ok":false,"error":{"code":"unsupported_url","message":"nope"}}""")
            runCurrent()
            assertEquals("unsupported_url", (err as HubClientException).body.code)
        }

    @Test fun unknownEventsAreSurfacedNotFatal() =
        runTest {
            val c = FakeConn()
            val client = HubClient(backgroundScope, FakeTransport(mutableListOf(c)), "ws://x", "t", ClientTiming(pingIntervalMs = 1_000_000))
            val seen = mutableListOf<HubEvent>()
            backgroundScope.launch { client.events.toList(seen) }
            runCurrent()
            client.start()
            runCurrent()
            c.incoming.trySend(fx("hello.json"))
            c.incoming.trySend("""{"t":"evt","evt":"future_thing","data":{"a":1}}""")
            c.incoming.trySend(fx("evt_volume.json"))
            runCurrent()
            assertTrue(seen[0] is HubEvent.Unknown && seen[1] is HubEvent.Volume)
        }

    @Test fun reconnectsWithBackoffAfterDrop() =
        runTest {
            val a = FakeConn()
            val b = FakeConn()
            val t = FakeTransport(mutableListOf(a, b))
            val client = HubClient(backgroundScope, t, "ws://x", "t", ClientTiming(pingIntervalMs = 1_000_000, backoffStartMs = 250))
            client.start()
            runCurrent()
            a.incoming.trySend(fx("hello.json"))
            runCurrent()
            a.incoming.close()
            runCurrent()
            assertTrue(client.state.value is ConnectionState.Disconnected)
            advanceTimeBy(300)
            runCurrent()
            assertEquals(2, t.calls)
            b.incoming.trySend(fx("hello.json"))
            runCurrent()
            assertTrue(client.state.value is ConnectionState.Connected)
        }

    @Test fun unauthorizedStopsRetrying() =
        runTest {
            val a = FakeConn(failureCode = 401).also { it.incoming.close() }
            val t = FakeTransport(mutableListOf(a))
            val client = HubClient(backgroundScope, t, "ws://x", "t")
            client.start()
            runCurrent()
            advanceTimeBy(5_000)
            runCurrent()
            assertEquals(ConnectionState.Unauthorized, client.state.value)
            assertEquals(1, t.calls)
        }

    @Test fun pointerMovesAreCoalesced() =
        runTest {
            val c = FakeConn()
            val client =
                HubClient(backgroundScope, FakeTransport(mutableListOf(c)), "ws://x", "t", ClientTiming(pingIntervalMs = 1_000_000, pointerFlushMs = 8))
            client.start()
            runCurrent()
            c.incoming.trySend(fx("hello.json"))
            runCurrent()
            repeat(10) { client.movePointer(1.0, 2.0) }
            advanceTimeBy(20)
            runCurrent()
            val moves = c.sent.filter { it.contains("\"m\"") }
            assertEquals(1, moves.size)
            assertEquals(10.0, Json.parseToJsonElement(moves[0]).jsonObject["dx"]!!.jsonPrimitive.content.toDouble(), 0.0)
            assertEquals(20.0, Json.parseToJsonElement(moves[0]).jsonObject["dy"]!!.jsonPrimitive.content.toDouble(), 0.0)
        }
}
