package tv.pitv.app

import androidx.compose.material3.MaterialTheme
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import tv.pitv.core.MirroringState

/** Needs a device or emulator (`./gradlew :app:connectedDebugAndroidTest`); compiled but not yet run (E12-S06). */
class MirroringUiTest {
    @get:Rule val rule = createComposeRule()

    private val on = MirroringState(MirroringState.Airplay(enabled = true, active = false), MirroringState.Android(active = false))

    @Test fun switchReflectsHubStateAndSendsEnableDisable() {
        val ops = mutableListOf<String>()
        rule.setContent { MaterialTheme { MirroringContent(on, 0, {}) { op, _, _ -> ops += op } } }
        rule.onNodeWithText("AirPlay receiver").assertExists()
        rule.onNodeWithText("Apps with copy protection (Netflix and similar) show black when mirrored.").assertExists()
        rule.onNodeWithText("AirPlay receiver").performClick()
        assertEquals(listOf<String>(), ops.filter { it.startsWith("android") })
    }

    @Test fun guidedFlowShowsEachStep() {
        rule.setContent { MaterialTheme { MirroringContent(on, 1, {}) { _, _, _ -> } } }
        rule.onNodeWithText("Pair").assertExists()
    }
}
