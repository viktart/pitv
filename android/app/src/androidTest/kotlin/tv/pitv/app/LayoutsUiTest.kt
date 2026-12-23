package tv.pitv.app

import android.content.Context
import android.graphics.Bitmap
import android.content.Intent
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.assert
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.hasScrollAction
import androidx.compose.ui.test.isRoot
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onAllNodesWithContentDescription
import androidx.compose.ui.test.onAllNodesWithTag
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.platform.io.PlatformTestStorageRegistry
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test

/**
 * Needs an emulator or device and a running fake hub (`./gradlew :app:connectedDebugAndroidTest`). Pass the hub with
 * `-Pandroid.testInstrumentationRunnerArguments.pitvHost=10.0.2.2:18771` and `...pitvToken=<token of a paired test device>`
 * (10.0.2.2 is the emulator's alias for the Mac's localhost). Without them these tests are skipped.
 */
class LayoutsUiTest {
    @get:Rule val rule = createEmptyComposeRule()
    private var scenario: ActivityScenario<MainActivity>? = null

    @After fun close() {
        scenario?.close()
    }

    private fun args() = InstrumentationRegistry.getArguments()

    /**
     * Saves what Compose renders in every window (the screen, then sheets and dialogs) to the test output, which Gradle copies
     * off the device. Uses Compose's own capture because a headless emulator's system screenshot comes out black.
     */
    private fun shot(name: String) {
        rule.waitForIdle()
        val roots = rule.onAllNodes(isRoot())
        for (i in 0 until roots.fetchSemanticsNodes().size) {
            val bitmap = roots[i].captureToImage().asAndroidBitmap()
            PlatformTestStorageRegistry.getInstance().openOutputFile(if (i == 0) "$name.png" else "$name-w$i.png")
                .use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
        }
    }

    private fun launch(
        layout: String,
        host: String? = null,
    ) {
        val hub = host ?: args().getString("pitvHost")
        val token = args().getString("pitvToken")
        assumeTrue("needs -Pandroid.testInstrumentationRunnerArguments.pitvHost / pitvToken", hub != null && token != null)
        val (h, port) = hub!!.split(":").let { it[0] to (it.getOrNull(1)?.toIntOrNull() ?: 8765) }
        val ctx = ApplicationProvider.getApplicationContext<Context>()
        val intent =
            Intent(ctx, MainActivity::class.java)
                .putExtra(MainActivity.EXTRA_TEST_HOST, h)
                .putExtra(MainActivity.EXTRA_TEST_PORT, port)
                .putExtra(MainActivity.EXTRA_TEST_TOKEN, token)
                .putExtra(MainActivity.EXTRA_TEST_LAYOUT, layout)
        scenario = ActivityScenario.launch(intent)
    }

    private fun waitFor(
        tag: String,
        timeoutMs: Long = 20_000,
    ) = rule.waitUntil(timeoutMs) { rule.onAllNodesWithTag(tag).fetchSemanticsNodes().isNotEmpty() }

    private fun waitConnected() =
        rule.waitUntil(20_000) { rule.onAllNodesWithContentDescription("Connection: Connected").fetchSemanticsNodes().isNotEmpty() }

    // ---- A: One remote

    @Test fun oneRemoteSwitchesSurfacesAndOpensTheDock() {
        launch("a")
        waitConnected()
        waitFor("dpad-ok")
        shot("a1-dpad")
        rule.onNodeWithText("Trackpad").performClick()
        waitFor("trackpad")
        shot("a2-trackpad")
        rule.onNodeWithText("Touch").performClick()
        waitFor("touch-surface")
        rule.onNodeWithText("D-pad").performClick()
        waitFor("dpad-ok")
        rule.onNodeWithTag("dock-apps").performClick()
        waitFor("app-youtube")
        rule.onNodeWithTag("tile-airplay").assertExists()
        shot("a3-sheet")
    }

    @Test fun oneRemoteKeyboardOffersLiveAndCompose() {
        launch("a")
        waitConnected()
        rule.onNodeWithTag("keyboard").performClick()
        waitFor("live-typing-field")
        shot("a4-keyboard")
        rule.onNodeWithText("Compose").performClick()
        waitFor("compose-field")
    }

    /**
     * Regression (2026-12-18): with a tall on-screen keyboard (clipboard chips, Cyrillic layout) the sheet content was taller
     * than the space above it, and the sheet and the IME inset fed each other: the sheet bounced between two positions about
     * 120 px apart forever, and Compose never went idle, which also hung the E2E tests. The content now scrolls.
     */
    @Test fun keyboardSheetScrollsAboveTheImeAndHoldsStill() {
        launch("a")
        waitConnected()
        rule.onNodeWithTag("keyboard").performClick()
        waitFor("live-typing-field")
        rule.onNodeWithText("Compose").performClick()
        waitFor("compose-field")
        rule.onNodeWithTag("keyboard-sheet-content").assert(hasScrollAction())
        Thread.sleep(1_500) // the IME slides in
        val tops =
            (1..8).map {
                Thread.sleep(200)
                rule.onNodeWithTag("keyboard-sheet-content").fetchSemanticsNode().boundsInRoot.top
            }
        assertEquals("the sheet keeps moving while the keyboard is up: $tops", 1, tops.distinct().size)
    }

    // ---- B: Adaptive

    @Test fun adaptiveMenuChangesTheControls() {
        launch("b")
        waitConnected()
        waitFor("dpad-ok")
        shot("b1-launcher")
        rule.onNodeWithTag("context-menu").performClick()
        rule.onNodeWithText("Browser & desktop").performClick()
        waitFor("trackpad")
        rule.onNodeWithTag("live-typing-field").assertExists()
        shot("b2-browse")
        rule.onNodeWithTag("bar-toggle").performClick()
        waitFor("dpad-ok")
    }

    // ---- C: Control center

    @Test fun controlCenterTabsAndHome() {
        launch("c")
        waitConnected()
        waitFor("dpad-ok")
        shot("c1-remote")
        rule.onNodeWithTag("tab-trackpad").performClick()
        waitFor("trackpad")
        rule.onNodeWithTag("tab-home").performClick()
        waitFor("tile-airplay")
        waitFor("app-youtube")
        rule.onNodeWithTag("system-row").assertExists()
        shot("c2-home")
    }

    // ---- D: Adaptive center

    private fun bounds(tag: String) = rule.onNodeWithTag(tag).fetchSemanticsNode().boundsInRoot

    @Test fun adaptiveCenterKeepsTheImportantControlsInEveryContext() {
        launch("d")
        waitConnected()
        waitFor("dpad-ok")
        waitFor("chip-youtube")
        waitFor("quick-tv")
        val always = listOf("quick-tv", "quick-keyboard", "quick-surface", "quick-controls", "bar-back", "bar-home", "play-pause", "volume-up")
        always.forEach { rule.onNodeWithTag(it).assertIsDisplayed() }
        val before = always.map(::bounds)
        shot("d1-launcher")
        rule.onNodeWithTag("quick-surface").performClick()
        waitFor("trackpad")
        rule.onNodeWithTag("context-menu").performClick()
        rule.onNodeWithText("Browser & desktop").performClick()
        waitFor("trackpad")
        rule.waitForIdle()
        always.forEach { rule.onNodeWithTag(it).assertIsDisplayed() }
        assertEquals("the controls must not move", before, always.map(::bounds))
        shot("d2-browse")
        rule.onNodeWithTag("quick-surface").performClick()
        waitFor("dpad-ok")
    }

    @Test fun adaptiveCenterShowsWhatIsPlaying() {
        val hub = HubFixture()
        assumeTrue("needs pitvHost / pitvToken", hub.available)
        hub.reset()
        try {
            launch("d")
            waitConnected()
            waitFor("paste-link")
            val dpad = bounds("dpad-ok")
            hub.play("https://example.com/adaptive-center.mp4")
            waitFor("mini-player")
            assertEquals("the D-pad must not move when a video starts", dpad, bounds("dpad-ok"))
            rule.onNodeWithTag("context-menu").performClick()
            rule.onNodeWithText("Player").performClick()
            rule.waitUntil(5_000) { rule.onAllNodesWithTag("mini-player").fetchSemanticsNodes().isEmpty() }
            shot("d3-player")
            rule.onNodeWithTag("quick-surface").performClick()
            waitFor("dpad-ok")
            rule.onNodeWithTag("mini-player").assertExists()
        } finally {
            hub.reset()
        }
    }

    @Test fun adaptiveCenterOpensTheControlCenter() {
        launch("d")
        waitConnected()
        waitFor("quick-controls")
        rule.onNodeWithTag("quick-controls").performClick()
        waitFor("tile-airplay")
        shot("d4-controls")
        rule.onNodeWithTag("system-row").performScrollTo().performClick()
        rule.waitUntil(5_000) { rule.onAllNodesWithText("Press and hold to confirm.").fetchSemanticsNodes().isNotEmpty() }
    }

    @Test fun adaptiveCenterKeyboardTile() {
        launch("d")
        waitConnected()
        waitFor("quick-keyboard")
        rule.onNodeWithTag("quick-keyboard").performClick()
        waitFor("live-typing-field")
    }

    // ---- switching and connection loss

    @Test fun layoutPickerSwitchesLive() {
        launch("a")
        waitConnected()
        rule.onNodeWithTag("settings-button").performClick()
        waitFor("layout-c")
        shot("s1-settings")
        rule.onNodeWithTag("layout-c").performClick()
        rule.onNodeWithTag("settings-back").performClick()
        waitFor("tab-home")
    }

    @Test fun bannerAndDisabledControlsWhenTheHubIsUnreachable() {
        launch("a", host = "10.0.2.2:9")
        waitFor("connection-banner")
        shot("s2-offline")
        rule.onNodeWithTag("retry-now").assertExists()
        rule.onNodeWithTag("dpad-ok").assertIsNotEnabled()
        rule.onNodeWithTag("settings-button").assertIsEnabled()
    }
}
