package tv.pitv.app

import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.getUnclippedBoundsInRoot
import androidx.compose.ui.test.isRoot
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onAllNodesWithContentDescription
import androidx.compose.ui.test.onAllNodesWithTag
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import androidx.test.platform.io.PlatformTestStorageRegistry
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test

/**
 * E13-S12: the video of the YouTube app in Now Playing. Needs an emulator or device and a running fake hub (see `LayoutsUiTest`),
 * which gives an opened app a window and a media session.
 */
class AppVideoUiTest {
    @get:Rule val rule = createEmptyComposeRule()
    private val hub = HubFixture()
    private var scenario: ActivityScenario<MainActivity>? = null

    @After fun close() {
        scenario?.close()
        if (hub.available) hub.closeApp("youtube")
    }

    private fun launch(layout: String) {
        assumeTrue("needs pitvHost / pitvToken", hub.available)
        val ctx = ApplicationProvider.getApplicationContext<Context>()
        scenario?.close()
        scenario =
            ActivityScenario.launch(
                Intent(ctx, MainActivity::class.java)
                    .putExtra(MainActivity.EXTRA_TEST_HOST, hub.name)
                    .putExtra(MainActivity.EXTRA_TEST_PORT, hub.port)
                    .putExtra(MainActivity.EXTRA_TEST_TOKEN, hub.token)
                    .putExtra(MainActivity.EXTRA_TEST_LAYOUT, layout),
            )
    }

    private fun shot(name: String) {
        rule.waitForIdle()
        val roots = rule.onAllNodes(isRoot())
        for (i in 0 until roots.fetchSemanticsNodes().size) {
            val bitmap = roots[i].captureToImage().asAndroidBitmap()
            PlatformTestStorageRegistry.getInstance().openOutputFile(if (i == 0) "$name.png" else "$name-w$i.png")
                .use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
        }
    }

    private fun waitFor(tag: String) = rule.waitUntil(20_000) { rule.onAllNodesWithTag(tag).fetchSemanticsNodes().isNotEmpty() }

    private fun waitForLabel(label: String) =
        rule.waitUntil(20_000) { rule.onAllNodesWithContentDescription(label).fetchSemanticsNodes().isNotEmpty() }

    private fun openVideo() = hub.play("https://www.youtube.com/watch?v=aqz-KE-bpKQ", tv.pitv.core.PlayMode.App)

    /** The YouTube app is opened without a video first, then a video starts: the D-pad stays where it was. */
    @Test fun everyLayoutShowsTheStripAndKeepsTheDpadStill() {
        for (layout in listOf("a", "b", "c", "d")) {
            assumeTrue("needs pitvHost / pitvToken", hub.available)
            hub.closeApp("youtube")
            hub.command("launch", buildJsonObject { put("app", "youtube") })
            launch(layout)
            waitFor("app-strip-empty")
            waitFor("dpad-ok")
            val before = rule.onNodeWithTag("dpad-ok").getUnclippedBoundsInRoot()
            openVideo()
            waitFor("app-strip")
            for (tag in listOf("app-seek-back", "app-play", "app-seek-forward", "app-next", "app-subtitles", "app-slower", "app-faster")) {
                rule.onNodeWithTag(tag).assertIsDisplayed()
            }
            assertEquals("layout $layout: the D-pad moved when the video started", before, rule.onNodeWithTag("dpad-ok").getUnclippedBoundsInRoot())
            shot("app-strip-$layout")
        }
    }

    @Test fun theStripAndTheFullPlayerControlTheVideo() {
        assumeTrue("needs pitvHost / pitvToken", hub.available)
        hub.closeApp("youtube")
        openVideo()
        launch("a")
        waitForLabel("Now playing: Big Buck Bunny")
        rule.onNodeWithTag("app-next").performClick()
        waitForLabel("Now playing: Video 2")
        rule.onNodeWithTag("app-play").performClick()
        rule.waitUntil(10_000) { rule.onAllNodesWithContentDescription("Play").fetchSemanticsNodes().isNotEmpty() }
        rule.onNodeWithTag("app-strip-title").performClick()
        waitFor("in-app")
        for (absent in listOf("up-next", "speed-1.5", "fill-screen")) {
            assertEquals(absent, 0, rule.onAllNodesWithTag(absent).fetchSemanticsNodes().size)
        }
        rule.onNodeWithContentDescription("Previous video").performScrollTo()
        shot("app-player")
        rule.onNodeWithTag("app-player-previous").performClick()
        waitForLabel("Now playing: Video 1")

        // The same full player is what the layouts' "Player" view shows.
        launch("d")
        waitFor("app-strip")
        rule.onNodeWithTag("context-menu").performClick()
        rule.onNodeWithText("Player").performClick()
        waitFor("in-app")
        shot("app-player-inline")
    }
}
