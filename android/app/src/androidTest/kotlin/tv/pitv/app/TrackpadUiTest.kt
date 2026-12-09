package tv.pitv.app

import androidx.compose.foundation.layout.size
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.test.click
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipe
import androidx.compose.ui.unit.dp
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

/** Real multi-touch on the trackpad (`./gradlew :app:connectedDebugAndroidTest`), with a recording sink instead of a hub. */
class TrackpadUiTest {
    @get:Rule val rule = createComposeRule()

    private class Recorder : TrackpadEvents {
        val events = mutableListOf<String>()
        var moveX = 0f
        var scrollY = 0f

        override fun move(dxDp: Float, dyDp: Float) {
            moveX += dxDp
            events += "move"
        }

        override fun scroll(dxDp: Float, dyDp: Float) {
            scrollY += dyDp
            events += "scroll"
        }

        override fun tap() {
            events += "tap"
        }

        override fun twoFingerTap() {
            events += "twoFingerTap"
        }

        override fun dragBegan() {
            events += "dragBegan"
        }

        override fun dragEnded() {
            events += "dragEnded"
        }
    }

    private fun padTest(body: (Recorder) -> Unit) {
        val rec = Recorder()
        rule.setContent { PiTvTheme { TrackpadPad(rec, Modifier.size(300.dp)) } }
        body(rec)
    }

    @Test fun tapClicks() =
        padTest { rec ->
            rule.onNodeWithTag("trackpad").performTouchInput { click(Offset(100f, 100f)) }
            rule.waitForIdle()
            assertEquals(listOf("tap"), rec.events)
        }

    @Test fun oneFingerDragMoves() =
        padTest { rec ->
            rule.onNodeWithTag("trackpad").performTouchInput { swipe(Offset(50f, 150f), Offset(250f, 150f), 300) }
            rule.waitForIdle()
            assertTrue(rec.events.isNotEmpty() && rec.events.all { it == "move" })
            assertTrue("moved right", rec.moveX > 0f)
        }

    @Test fun twoFingerDragScrollsAndNeverMoves() =
        padTest { rec ->
            rule.onNodeWithTag("trackpad").performTouchInput {
                down(0, Offset(100f, 400f))
                down(1, Offset(200f, 400f))
                repeat(6) {
                    moveBy(0, Offset(0f, -40f), 30)
                    moveBy(1, Offset(0f, -40f), 30)
                }
                up(0)
                up(1)
            }
            rule.waitForIdle()
            assertTrue(rec.events.isNotEmpty() && rec.events.all { it == "scroll" })
            assertTrue("scrolled up", rec.scrollY < 0f)
        }

    @Test fun quickTwoFingerTapRightClicks() =
        padTest { rec ->
            rule.onNodeWithTag("trackpad").performTouchInput {
                down(0, Offset(100f, 200f))
                down(1, Offset(200f, 200f))
                advanceEventTime(60)
                up(0)
                up(1)
            }
            rule.waitForIdle()
            assertEquals(listOf("twoFingerTap"), rec.events)
        }
}
