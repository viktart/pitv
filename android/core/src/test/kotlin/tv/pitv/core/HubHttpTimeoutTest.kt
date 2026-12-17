package tv.pitv.core

import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import java.io.IOException
import java.net.ServerSocket
import kotlin.concurrent.thread

/** The Connect button must never wait forever on a hub that takes the connection but never answers. */
class HubHttpTimeoutTest {
    /** Accepts connections and reads the request, then says nothing: the lost-response case. */
    private fun silentServer(): ServerSocket {
        val server = ServerSocket(0)
        thread(isDaemon = true) {
            val open = mutableListOf<java.net.Socket>()
            try {
                while (true) open += server.accept().also { it.getInputStream().read(ByteArray(512)) }
            } catch (_: IOException) {
                open.forEach { runCatching { it.close() } }
            }
        }
        return server
    }

    @Test fun infoFailsInsteadOfWaitingForeverWhenTheHubNeverAnswers() {
        val server = silentServer()
        try {
            val http = HubHttp("http://127.0.0.1:${server.localPort}", requestTimeoutMs = 400)
            val t0 = System.nanoTime()
            try {
                runBlocking { http.info() }
                fail("expected a timeout")
            } catch (e: IOException) {
                val ms = (System.nanoTime() - t0) / 1_000_000
                assertTrue("gave up after $ms ms", ms in 300..5_000)
            }
        } finally {
            server.close()
        }
    }

    @Test fun aCallerSuppliedClientWithNoReadTimeoutStillGetsOne() {
        val server = silentServer()
        try {
            val noLimit = defaultOkHttp() // readTimeout(0): fine for a WebSocket, fatal for a one-shot request
            val http = HubHttp("http://127.0.0.1:${server.localPort}", client = noLimit, requestTimeoutMs = 400)
            try {
                runBlocking { http.pairStart(PairStartRequest("test", "android")) }
                fail("expected a timeout")
            } catch (_: IOException) {
                // expected
            }
        } finally {
            server.close()
        }
    }

    @Test fun theDefaultLimitIsShortEnoughToNotLookLikeAHang() {
        assertTrue(HubHttp.REQUEST_TIMEOUT_MS in 5_000..15_000)
    }
}
