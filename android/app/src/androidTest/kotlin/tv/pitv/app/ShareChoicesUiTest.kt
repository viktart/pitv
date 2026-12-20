package tv.pitv.app

import android.content.Context
import android.content.Intent
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onAllNodesWithTag
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.performClick
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test

/**
 * E13-S10: the share dialog lists "Open in YouTube" first for a YouTube link and the classic three for any other link or when the
 * hub does not answer. Against a fake hub (`pitvHost` / `pitvToken`, see CLAUDE.md); skipped without them.
 */
class ShareChoicesUiTest {
    @get:Rule val rule = createEmptyComposeRule()
    private val hub = HubFixture()
    private val ctx = ApplicationProvider.getApplicationContext<Context>()
    private var scenario: ActivityScenario<*>? = null

    @Before fun setUp() {
        assumeTrue("needs pitvHost / pitvToken", hub.available)
        hub.reset()
    }

    @After fun tearDown() {
        scenario?.close()
        if (hub.available) hub.reset()
    }

    /** Opens the app once, so the share target finds a paired hub (the test launch stores it); [port] 9 is a hub that is not there. */
    private fun pairWith(port: Int) {
        ActivityScenario.launch<MainActivity>(
            Intent(ctx, MainActivity::class.java)
                .putExtra(MainActivity.EXTRA_TEST_HOST, hub.name)
                .putExtra(MainActivity.EXTRA_TEST_PORT, port)
                .putExtra(MainActivity.EXTRA_TEST_TOKEN, hub.token),
        ).close()
    }

    private fun share(text: String) {
        scenario =
            ActivityScenario.launch<ShareActivity>(
                Intent(ctx, ShareActivity::class.java).setAction(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text),
            )
    }

    private fun label(i: Int): String? =
        rule.onAllNodesWithTag("share-choice-$i").fetchSemanticsNodes().firstOrNull()
            ?.config?.getOrNull(SemanticsProperties.Text)?.joinToString("") { it.text }

    private fun labels() = (0..5).mapNotNull(::label)

    private fun waitForChoices(timeoutMs: Long) = rule.waitUntil(timeoutMs) { label(0) != null }

    @Test fun aYouTubeLinkListsTheAppFirst() {
        pairWith(hub.port)
        share("Look at this https://youtu.be/dQw4w9WgXcQ?si=x")
        waitForChoices(5_000)
        assertEquals(listOf("Open in YouTube", "Play now", "Add to queue", "Open in browser"), labels())
        assertNull(label(4))
    }

    @Test fun anyOtherLinkKeepsTheClassicThree() {
        pairWith(hub.port)
        share("https://example.com/page")
        waitForChoices(5_000)
        assertEquals(listOf("Play now", "Add to queue", "Open in browser"), labels())
    }

    @Test fun aHubThatDoesNotAnswerGivesTheClassicThreeWithinASecond() {
        pairWith(9)
        share("https://youtu.be/dQw4w9WgXcQ")
        waitForChoices(1_000)
        assertEquals(listOf("Play now", "Add to queue", "Open in browser"), labels())
    }

    @Test fun tappingOpenInYouTubeOpensTheAppOnTheTv() {
        pairWith(hub.port)
        share("https://youtu.be/dQw4w9WgXcQ")
        waitForChoices(5_000)
        rule.onNodeWithTag("share-choice-0").performClick()
        rule.waitUntil(10_000) { hub.foregroundApp() == "youtube" }
        assertEquals("youtube", hub.foregroundApp())
    }
}
