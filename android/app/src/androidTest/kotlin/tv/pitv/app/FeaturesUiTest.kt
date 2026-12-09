package tv.pitv.app

import android.content.Context
import android.content.Intent
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.click
import androidx.compose.ui.test.longClick
import androidx.compose.ui.test.onAllNodesWithContentDescription
import androidx.compose.ui.test.onAllNodesWithTag
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performTouchInput
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import org.junit.After
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import tv.pitv.core.PlayMode

/**
 * The `[fake]` acceptance criteria of E10-S02 (now playing), S05 (apps), S06 (actions) and S07 (settings) on Android,
 * against a fake hub. Needs the same hub arguments as [LayoutsUiTest]; skipped without them.
 */
class FeaturesUiTest {
    @get:Rule val rule = createEmptyComposeRule()
    private val hub = HubFixture()
    private var scenario: ActivityScenario<MainActivity>? = null

    @Before fun setUp() {
        assumeTrue("needs pitvHost / pitvToken", hub.available)
        hub.reset()
    }

    @After fun tearDown() {
        scenario?.close()
        if (hub.available) hub.reset()
    }

    private fun launch(layout: String) {
        val ctx = ApplicationProvider.getApplicationContext<Context>()
        scenario =
            ActivityScenario.launch(
                Intent(ctx, MainActivity::class.java)
                    .putExtra(MainActivity.EXTRA_TEST_HOST, hub.name)
                    .putExtra(MainActivity.EXTRA_TEST_PORT, hub.port)
                    .putExtra(MainActivity.EXTRA_TEST_TOKEN, hub.token)
                    .putExtra(MainActivity.EXTRA_TEST_LAYOUT, layout),
            )
        rule.waitUntil(20_000) { rule.onAllNodesWithContentDescription("Connection: Connected").fetchSemanticsNodes().isNotEmpty() }
    }

    private fun waitForTag(
        tag: String,
        timeoutMs: Long = 20_000,
    ) = rule.waitUntil(timeoutMs) { rule.onAllNodesWithTag(tag).fetchSemanticsNodes().isNotEmpty() }

    private fun waitForText(
        text: String,
        timeoutMs: Long = 20_000,
    ) = rule.waitUntil(timeoutMs) { rule.onAllNodesWithText(text, substring = true).fetchSemanticsNodes().isNotEmpty() }

    private fun waitGone(
        text: String,
        timeoutMs: Long = 20_000,
    ) = rule.waitUntil(timeoutMs) { rule.onAllNodesWithText(text, substring = true).fetchSemanticsNodes().isEmpty() }

    // ---- E10-S02 now playing

    @Test fun nowPlayingShowsTheItemSeeksAndManagesTheQueue() {
        hub.play()
        hub.play("https://www.youtube.com/watch?v=aqz-KE-bpKQ", PlayMode.Queue)
        launch("c")
        waitForTag("mini-player")
        rule.onNodeWithTag("mini-player").performClick()

        // Title, scrubber, live badge slot, queue count and the Stop button are all in the player sheet.
        waitForTag("scrubber")
        rule.onNodeWithText("Stop").assertExists()
        rule.onNodeWithTag("up-next").assertExists()
        waitForText("1 in queue")

        // Seeking: the buttons move the hub's position by 10 s; the scrubber seeks on release (seek_to).
        val before = hub.position()
        rule.onNodeWithTag("seek-forward").performClick()
        rule.waitUntil(10_000) { hub.position() > before + 6 }
        // Releasing the scrubber at 80% is a `seek_to`: the hub jumps to about 80% of the length.
        val length = hub.duration()
        assertTrue("fake media has a length", length > 20)
        rule.onNodeWithTag("scrubber").performTouchInput { click(Offset(width * 0.8f, centerY)) }
        rule.waitUntil(10_000) { hub.position() > length * 0.7 }

        // Queue sheet: remove the queued item.
        rule.onNodeWithTag("up-next").performClick()
        waitForText("Up next")
        rule.onNodeWithText("Remove").performClick()
        rule.waitUntil(10_000) { hub.queueLength() == 0 }

        // Stop ends playback and the mini player goes away.
        rule.onNodeWithText("Stop").performClick()
        rule.waitUntil(10_000) { rule.onAllNodesWithTag("mini-player").fetchSemanticsNodes().isEmpty() }
    }

    // ---- E10-S05 apps, S06 actions

    @Test fun appsLaunchAndTheCloseConfirmationAppears() {
        runCatching { hub.closeApp("youtube") }
        launch("c")
        rule.onNodeWithText("Home").performClick()
        waitForTag("app-youtube")
        rule.onNodeWithTag("app-youtube").performClick()
        rule.waitUntil(15_000) { hub.appRunning("youtube") }
        // Long-press offers Close, and cancelling leaves the app running.
        rule.onNodeWithTag("app-youtube").performTouchInput { longClick() }
        waitForText("Close YouTube?")
        rule.onNodeWithText("Cancel").performClick()
        waitGone("Close YouTube?")
        assertTrue(hub.appRunning("youtube"))
        rule.onNodeWithTag("app-youtube").performTouchInput { longClick() }
        waitForText("Close YouTube?")
        rule.onNodeWithText("Close").performClick()
        rule.waitUntil(10_000) { !hub.appRunning("youtube") }
    }

    @Test fun actionsRunWithAToastAndDangerousOnesAskFirst() {
        launch("c")
        rule.onNodeWithText("Home").performClick()
        waitForTag("action-hello")
        rule.onNodeWithTag("action-hello").performScrollTo().performClick()
        waitForText("Say hello: done")

        rule.onNodeWithTag("action-danger").performScrollTo().performClick()
        waitForText("Run this on the TV?")
        rule.onNodeWithText("Cancel").performClick()
        waitGone("Run this on the TV?")
        rule.onNodeWithTag("action-danger").performClick()
        waitForText("Run this on the TV?")
        rule.onNodeWithText("Run").performClick()
        waitGone("Run this on the TV?")
    }

    // ---- E10-S07 settings

    @Test fun settingsShowTheHubDevicesAndSystemStatus() {
        launch("c")
        rule.onNodeWithTag("settings-button").performClick()
        waitForText("UITest Hub")
        rule.onNodeWithText("(this phone)", substring = true).assertExists()
        rule.onNodeWithText("Add another Pi TV", substring = true).assertExists()
        rule.onNodeWithTag("share-default").performScrollTo().assertExists()
        rule.onNodeWithTag("hardware-volume-switch").performScrollTo().assertExists()
        rule.onNodeWithTag("nav-system").performScrollTo().performClick()
        waitForText("CPU")
        waitForText("yt-dlp")
        // Power controls are hold-to-confirm buttons (no text node: they speak "…press and hold to confirm").
        listOf("Restart hub", "Reboot Pi", "Shut down").forEach { rule.onNodeWithTag("hold-$it").performScrollTo().assertExists() }
    }
}
