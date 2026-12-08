package tv.pitv.core

import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.IOException

class ShareTest {
    @Test fun extractsFirstUrl() {
        assertEquals("https://youtu.be/abc?t=5", ShareUrl.extract("Watch this: https://youtu.be/abc?t=5 wow"))
        assertEquals("https://example.com/a.mp4", ShareUrl.extract("(https://example.com/a.mp4)."))
        assertNull(ShareUrl.extract("no link"))
        assertNull(ShareUrl.extract("ftp://x.org"))
    }

    private val ok = PlayResponse("starting")

    @Test fun sendsWithShareSource() =
        runTest {
            var seen: PlayRequest? = null
            val out =
                ShareService().send("https://youtu.be/x", PlayMode.Queue, "tok", "http://h:8765", play = { _, t, r ->
                    assertEquals("tok", t)
                    seen = r
                    ok
                })
            assertTrue(out is ShareOutcome.Sent)
            assertEquals("share-android", seen?.source)
            assertEquals(PlayMode.Queue, seen?.mode)
        }

    @Test fun missingTokenOr401MeansRepair() =
        runTest {
            assertEquals(ShareOutcome.NeedsRepair, ShareService().send("https://x", PlayMode.Auto, null, "http://h"))
            val out =
                ShareService().send("https://x", PlayMode.Auto, "t", "http://h", play = {
                        _,
                        _,
                        _,
                    ->
                    throw HubClientException(ApiErrorBody("unauthorized", "no"))
                })
            assertEquals(ShareOutcome.NeedsRepair, out)
        }

    @Test fun rejectionIsNotRetried() =
        runTest {
            var calls = 0
            val out =
                ShareService().send("https://x", PlayMode.Auto, "t", "http://h", play = {
                        _,
                        _,
                        _,
                    ->
                    calls++
                    throw HubClientException(ApiErrorBody("unsupported_url", "bad link"))
                })
            assertEquals(ShareOutcome.Rejected("bad link"), out)
            assertEquals(1, calls)
        }

    @Test fun reResolvesOnceThenSucceeds() =
        runTest {
            val hosts = mutableListOf<String>()
            val out =
                ShareService(retryDelayMs = 1).send("https://x", PlayMode.Auto, "t", "http://old", resolve = { "http://new" }, play = { b, _, _ ->
                    hosts += b
                    if (b == "http://old") throw IOException("down") else ok
                })
            assertTrue(out is ShareOutcome.Sent)
            assertEquals(listOf("http://old", "http://new"), hosts)
        }

    @Test fun givesUpAfterBudget() =
        runTest {
            var t = 0L
            val out =
                ShareService(budgetMs = 50, retryDelayMs = 10, now = { t.also { t += 20 } }).send("https://x", PlayMode.Auto, "t", "http://h", play = {
                        _,
                        _,
                        _,
                    ->
                    throw IOException("down")
                })
            assertEquals(ShareOutcome.Unreachable, out)
        }
}
