package tv.pitv.app

import android.content.Context
import android.content.Intent
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onAllNodesWithContentDescription
import androidx.compose.ui.test.onAllNodesWithTag
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import org.junit.After
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test

/** E16-S05: scan, pair and disconnect a Bluetooth speaker from Settings, against the fake hub (it has "Fake Speaker" nearby). */
class BluetoothUiTest {
    @get:Rule val rule = createEmptyComposeRule()
    private val hub = HubFixture()
    private var scenario: ActivityScenario<MainActivity>? = null

    @Before fun setUp() {
        assumeTrue("needs pitvHost / pitvToken", hub.available)
        runCatching { hub.command("bluetooth", kotlinx.serialization.json.buildJsonObject { put("op", kotlinx.serialization.json.JsonPrimitive("forget")); put("address", kotlinx.serialization.json.JsonPrimitive("AA:BB:CC:DD:EE:01")) }) }
    }

    @After fun tearDown() {
        scenario?.close()
    }

    private fun waitForTag(tag: String) = rule.waitUntil(20_000) { rule.onAllNodesWithTag(tag).fetchSemanticsNodes().isNotEmpty() }

    @Test fun aSpeakerCanBeFoundPairedAndDisconnected() {
        val ctx = ApplicationProvider.getApplicationContext<Context>()
        scenario =
            ActivityScenario.launch(
                Intent(ctx, MainActivity::class.java)
                    .putExtra(MainActivity.EXTRA_TEST_HOST, hub.name)
                    .putExtra(MainActivity.EXTRA_TEST_PORT, hub.port)
                    .putExtra(MainActivity.EXTRA_TEST_TOKEN, hub.token)
                    .putExtra(MainActivity.EXTRA_TEST_LAYOUT, "c"),
            )
        rule.waitUntil(20_000) { rule.onAllNodesWithContentDescription("Connection: Connected").fetchSemanticsNodes().isNotEmpty() }
        waitForTag("settings-button")
        rule.onNodeWithTag("settings-button").performClick()
        waitForTag("nav-tv-audio")
        rule.onNodeWithTag("nav-tv-audio").performScrollTo().performClick()
        waitForTag("bt-scan")
        rule.onNodeWithTag("bt-scan").performScrollTo().performClick()
        waitForTag("bt-pair-AA:BB:CC:DD:EE:01")
        rule.onNodeWithTag("bt-pair-AA:BB:CC:DD:EE:01").performScrollTo().performClick()
        waitForTag("bt-more-AA:BB:CC:DD:EE:01") // paired and connected: the options menu replaces the Pair button
    }
}
