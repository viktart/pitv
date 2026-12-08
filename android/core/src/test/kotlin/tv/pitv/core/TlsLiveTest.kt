package tv.pitv.core

import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Assume.assumeNotNull
import org.junit.Test

/** Runs only with PITV_TLS_HOST=host:port pointing at a hub started with `hub.tls: true`. */
class TlsLiveTest {
    @Test fun probePinsTheHubAndAWrongFingerprintIsRejected() =
        runBlocking {
            val hostPort = System.getenv("PITV_TLS_HOST")
            assumeNotNull(hostPort)
            val (host, port) = hostPort.split(":").let { it[0] to it[1].toInt() }
            val (info, presented) = Pinning.probe(host, port)
            assertTrue(info.tls)
            assertEquals(info.tlsFingerprint, presented)
            val good = HubHttp("https://$host:$port", client = Pinning.pinnedClient(defaultOkHttp(), presented))
            assertTrue(good.info().tls)
            val bad = HubHttp("https://$host:$port", client = Pinning.pinnedClient(defaultOkHttp(), "00:".repeat(31) + "00"))
            try {
                bad.info()
                fail("a wrong pin must fail")
            } catch (_: Exception) {
            }
        }
}
