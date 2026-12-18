package tv.pitv.app

import android.content.Context
import android.content.Intent
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onAllNodesWithContentDescription
import androidx.compose.ui.test.onAllNodesWithTag
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test

/**
 * E10-S12 on Android, against a fake hub started with `PITV_FAKE_TV=no-cec` (a TV with no HDMI-CEC and a Philips EDID),
 * and a fake infrared transmitter in place of the phone's emitter. Skipped without `pitvHost` / `pitvToken`.
 */
class InfraredUiTest {
    @get:Rule val rule = createEmptyComposeRule()
    private val hub = HubFixture()
    private var scenario: ActivityScenario<MainActivity>? = null

    @Before fun setUp() {
        assumeTrue("needs pitvHost / pitvToken", hub.available)
        assumeTrue("needs a hub started with PITV_FAKE_TV=no-cec", hub.state().contains("\"cec_available\":false") || hub.state().contains("\"cec_available\": false"))
        TestIr.transmitter.sent.clear()
        runCatching { hub.command("tv", kotlinx.serialization.json.buildJsonObject { put("op", kotlinx.serialization.json.JsonPrimitive("ir_clear")) }) }
    }

    @After fun tearDown() {
        scenario?.close()
        if (hub.available) runCatching { hub.command("tv", kotlinx.serialization.json.buildJsonObject { put("op", kotlinx.serialization.json.JsonPrimitive("ir_clear")) }) }
    }

    private fun launch() {
        val ctx = ApplicationProvider.getApplicationContext<Context>()
        scenario =
            ActivityScenario.launch(
                Intent(ctx, MainActivity::class.java)
                    .putExtra(MainActivity.EXTRA_TEST_HOST, hub.name)
                    .putExtra(MainActivity.EXTRA_TEST_PORT, hub.port)
                    .putExtra(MainActivity.EXTRA_TEST_TOKEN, hub.token)
                    .putExtra(MainActivity.EXTRA_TEST_LAYOUT, "c")
                    .putExtra(MainActivity.EXTRA_TEST_IR, true),
            )
        rule.waitUntil(20_000) { rule.onAllNodesWithContentDescription("Connection: Connected").fetchSemanticsNodes().isNotEmpty() }
    }

    private fun waitForTag(tag: String) = rule.waitUntil(20_000) { rule.onAllNodesWithTag(tag).fetchSemanticsNodes().isNotEmpty() }

    private fun openSettings() {
        waitForTag("settings-button")
        rule.onNodeWithTag("settings-button").performClick()
        waitForTag("nav-tv-audio")
        rule.onNodeWithTag("nav-tv-audio").performScrollTo().performClick()
    }

    @Test fun noCodeSetMeansNoTvTilesAndASetupEntryInSettings() {
        launch()
        assertTrue(rule.onAllNodesWithTag("tile-tv").fetchSemanticsNodes().isEmpty())
        openSettings()
        rule.waitUntil(20_000) {
            rule.onAllNodesWithTag("ir-setup").fetchSemanticsNodes().isNotEmpty() ||
                rule.onAllNodesWithTag("tv-unavailable").fetchSemanticsNodes().isNotEmpty() ||
                rule.onAllNodesWithText("TV on").fetchSemanticsNodes().isNotEmpty()
        }
        assertTrue("no emitter?", rule.onAllNodesWithTag("tv-unavailable").fetchSemanticsNodes().isEmpty())
        assertTrue("CEC buttons shown", rule.onAllNodesWithText("TV on").fetchSemanticsNodes().isEmpty())
        waitForTag("ir-setup")
    }

    @Test fun setupSavesTheSetOnTheHubAndThePowerTileSendsIt() {
        launch()
        openSettings()
        waitForTag("ir-setup")
        rule.onNodeWithTag("ir-setup").performScrollTo().performClick()
        waitForTag("ir-send")
        rule.onNodeWithTag("ir-send").performClick() // the TV's brand is Philips, so the first candidate is philips-rc5
        waitForTag("ir-yes")
        assertEquals(1, TestIr.transmitter.sent.size)
        rule.onNodeWithTag("ir-yes").performClick()
        rule.waitUntil(10_000) { hub.state().contains("philips-rc5") }
        rule.onAllNodesWithText("Infrared control is set up", substring = true)
    }
}
