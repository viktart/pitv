package tv.pitv.core

import kotlinx.coroutines.delay
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** E13-S10: which buttons the share dialog shows, driven by the shared fixtures. */
class ShareChoicesTest {
    private val dir = File("../../protocol/fixtures").canonicalFile

    private fun options(file: String) = PitvJson.decodeFromString(PlayOptions.serializer(), File(dir, file).readText())

    @Test fun theHubsOrderIsKeptAndTheAppComesFirstForYouTube() {
        val choices = ShareChoices.make(options("play_options_youtube.json"))
        assertEquals(listOf("Open in YouTube", "Play now", "Add to queue", "Open in browser"), choices.map { it.label })
        assertEquals(PlayMode.App, choices.first().mode)
        assertEquals("youtube", choices.first().app)
        assertEquals(listOf(PlayMode.Now, PlayMode.Queue, PlayMode.Browser), choices.drop(1).map { it.mode })
    }

    @Test fun anyOtherLinkGetsTheClassicThreeInTheOldOrder() {
        assertEquals(ShareChoices.classic, ShareChoices.make(options("play_options_other.json")))
        assertEquals(listOf("Play now", "Add to queue", "Open in browser"), ShareChoices.classic.map { it.label })
    }

    @Test fun noAnswerGivesTheClassicThree() = assertEquals(ShareChoices.classic, ShareChoices.make(null))

    @Test fun aModeThisAppDoesNotKnowIsSkipped() {
        val choices = ShareChoices.make(options("play_options_unknown_mode.json"))
        assertEquals(listOf("Open in YouTube", "Play now", "Add to queue", "Open in browser"), choices.map { it.label })
    }

    @Test fun autoAnAppWithoutAnIdAndTitlesAreHandled() {
        val odd = PlayOptions("https://x", "browser", listOf(PlayOption("auto"), PlayOption("app")))
        assertEquals(ShareChoices.classic, ShareChoices.make(odd))
        val titled = PlayOptions("https://x", "ytdlp", listOf(PlayOption("app", "tube"), PlayOption("app", "b", "Brave")))
        assertEquals(listOf("Open in tube", "Open in Brave"), ShareChoices.make(titled).map { it.label })
    }

    @Test fun anUnknownModeInThePlayModeEnumIsNotAThing() {
        assertEquals(PlayMode.App, PitvJson.decodeFromString(PlayMode.serializer(), "\"app\""))
        assertEquals("\"app\"", PitvJson.encodeToString(PlayMode.serializer(), PlayMode.App))
    }

    @Test fun optionsAreFetchedOnceWithTheTokenAndNoRetry() =
        runTest {
            var calls = 0
            val got =
                ShareService().options("https://youtu.be/x", "tok", "http://h:8765", fetch = { b, t, u ->
                    calls++
                    assertEquals("http://h:8765" to "tok", b to t)
                    assertEquals("https://youtu.be/x", u)
                    options("play_options_youtube.json")
                })
            assertEquals("app", got?.options?.first()?.mode)
            assertEquals(1, calls)
        }

    @Test fun anOlderHubAnErrorAndNoTokenAllMeanNoOptions() =
        runTest {
            val old = ShareService().options("https://x", "t", "http://h", fetch = { _, _, _ -> throw HubClientException(ApiErrorBody("not_found", "no")) })
            assertNull(old)
            val broken = ShareService().options("https://x", "t", "http://h", fetch = { _, _, _ -> throw java.io.IOException("down") })
            assertNull(broken)
            assertNull(ShareService().options("https://x", null, "http://h"))
        }

    @Test fun aSlowHubIsNotWaitedFor() =
        runTest {
            val got =
                ShareService().options("https://x", "t", "http://h", timeoutMs = 100, fetch = { _, _, _ ->
                    delay(5_000)
                    options("play_options_youtube.json")
                })
            assertNull(got)
        }

    @Test fun sendingTheAppModeCarriesTheAppId() =
        runTest {
            var seen: PlayRequest? = null
            val out =
                ShareService().send("https://youtu.be/x", PlayMode.App, "tok", "http://h:8765", app = "youtube", play = { _, _, r ->
                    seen = r
                    PlayResponse("opened_in_app", app = "youtube")
                })
            assertTrue(out is ShareOutcome.Sent)
            assertEquals(PlayMode.App, seen?.mode)
            assertEquals("youtube", seen?.app)
            val json = PitvJson.encodeToString(PlayRequest.serializer(), seen!!)
            assertTrue(json, json.contains("\"mode\":\"app\"") && json.contains("\"app\":\"youtube\""))
        }
}
