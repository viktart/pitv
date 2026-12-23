package tv.pitv.app

import androidx.compose.material3.Text
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTouchInput
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

/** The scroll buttons keep scrolling while held (owner feedback 2026-12-23). Needs no hub. */
class HoldRepeatButtonTest {
    @get:Rule val rule = createComposeRule()
    private var steps = 0
    private var repeats = 0

    private fun show() {
        rule.setContent { HoldRepeatButton({ steps++ }, { repeats++ }, Modifier.testTag("hold")) { Text("Scroll") } }
    }

    @Test fun aTapIsOneStep() {
        show()
        rule.onNodeWithTag("hold").performClick()
        rule.waitForIdle()
        assertEquals(1 to 0, steps to repeats)
    }

    @Test fun holdingKeepsGoingUntilTheFingerLifts() {
        show()
        rule.mainClock.autoAdvance = false
        rule.onNodeWithTag("hold").performTouchInput { down(center) }
        rule.mainClock.advanceTimeBy(1_500)
        rule.onNodeWithTag("hold").performTouchInput { up() }
        rule.mainClock.advanceTimeBy(100)
        val atLift = repeats
        rule.mainClock.advanceTimeBy(1_000)
        assertEquals("one step for the press, none for the lift", 1, steps)
        assertTrue("repeated while held: $atLift", atLift > 10)
        assertEquals("stopped on lift", atLift, repeats)
    }
}
