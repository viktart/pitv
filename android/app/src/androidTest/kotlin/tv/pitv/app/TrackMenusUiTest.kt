package tv.pitv.app

import android.content.Context
import android.content.Intent
import androidx.compose.ui.test.assertIsSelected
import androidx.compose.ui.test.assertTextEquals
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onAllNodesWithTag
import androidx.compose.ui.test.onFirst
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.After
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test

/**
 * E13-S11: a video in a web page. Needs a fake hub with `tools/fake-page-video.py` playing the part of the browser extension;
 * pass `pitvHost`, `pitvToken` and `pitvPage=1` (see [LayoutsUiTest]). Without them it is skipped.
 */
class TrackMenusUiTest {
    @get:Rule val rule = createEmptyComposeRule()
    private var scenario: ActivityScenario<MainActivity>? = null

    @After fun close() {
        scenario?.close()
    }

    private fun waitFor(tag: String) = rule.waitUntil(20_000) { rule.onAllNodesWithTag(tag).fetchSemanticsNodes().isNotEmpty() }

    private fun open(menu: String) = rule.onNodeWithTag("track-menu-$menu").performScrollTo().performClick()

    @Test fun aPageVideoHasSubtitleAudioAndQualityMenus() {
        val args = InstrumentationRegistry.getArguments()
        val hub = args.getString("pitvHost")
        val token = args.getString("pitvToken")
        assumeTrue("needs pitvHost, pitvToken and pitvPage=1", hub != null && token != null && args.getString("pitvPage") == "1")
        val (host, port) = hub!!.split(":").let { it[0] to (it.getOrNull(1)?.toIntOrNull() ?: 8765) }
        val intent =
            Intent(ApplicationProvider.getApplicationContext<Context>(), MainActivity::class.java)
                .putExtra(MainActivity.EXTRA_TEST_HOST, host)
                .putExtra(MainActivity.EXTRA_TEST_PORT, port)
                .putExtra(MainActivity.EXTRA_TEST_TOKEN, token)
                .putExtra(MainActivity.EXTRA_TEST_LAYOUT, "a")
        scenario = ActivityScenario.launch(intent)

        waitFor("mini-player")
        rule.onNodeWithTag("mini-player").performClick()
        waitFor("track-menu-subtitles")
        rule.onNodeWithTag("in-browser").assertExists()
        rule.onNodeWithTag("fill-screen").assertExists()

        open("subtitles")
        listOf("Off", "English SDH", "English full", "Polski pełne", "Deutsch", "Français").forEach { rule.onNodeWithText(it).assertExists() }
        rule.onNodeWithText("English full").assertIsSelected()
        rule.onNodeWithText("Polski pełne").performClick()

        // the checkmark moves with the hub's next event
        open("subtitles")
        rule.waitUntil(10_000) { runCatching { rule.onNodeWithText("Polski pełne").assertIsSelected() }.isSuccess }
        rule.onNodeWithText("Off").performClick()

        open("quality")
        listOf("480p", "720p", "1080p").forEach { rule.onNodeWithText(it).assertExists() }
        rule.onNodeWithText("720p").assertIsSelected()
        rule.onNodeWithText("720p").performClick()

        // Owner feedback 2026-12-23: a series' season and episode, volume on this screen, and subtitle settings.
        // (tools/fake-page-video.py --series)
        waitFor("track-menu-season")
        rule.onNodeWithTag("track-menu-episode").assertExists()
        rule.onAllNodesWithTag("volume-slider").onFirst().assertExists()
        rule.onNodeWithTag("subtitle-settings").performScrollTo().performClick()
        waitFor("subtitle-size-up")
        rule.onNodeWithTag("subtitle-size-up").performScrollTo().performClick()
        rule.waitUntil(10_000) { runCatching { rule.onNodeWithTag("subtitle-size-value").assertTextEquals("125 %") }.isSuccess }
        rule.onNodeWithTag("subtitle-reset").performScrollTo().performClick()
        rule.waitUntil(10_000) { runCatching { rule.onNodeWithTag("subtitle-size-value").assertTextEquals("100 %") }.isSuccess }
    }
}
