package tv.pitv.app

import androidx.compose.ui.geometry.Offset
import org.junit.Assert.assertEquals
import org.junit.Test
import tv.pitv.core.TouchRules

class FingerTravelTest {
    @Test fun travelIsTheDistanceFromTouchDownInDp() {
        val (x, y) = fingerTravel(Offset(100f, 200f), Offset(210f, 180f), density = 2.75f)
        assertEquals(40.0, x, 0.01)
        assertEquals(-7.27, y, 0.01)
    }

    @Test fun aSlowSlideOfFortyDpScrubsAboutFiveSecondsHoweverManyEventsArrive() {
        // Found on the owner's phone: the loop added each event's displacement to a running total, so travel grew quadratically
        // and a short slide scrubbed minutes. The finger moves 40 dp over 1 s in 60 events: the target must move 5 s.
        val g = TouchRules.Gesture(startX = 100.0, width = 400.0, scrubbing = true, startPosition = 100.0, duration = 600.0)
        val down = Offset(300f, 500f)
        val density = 2.75f
        for (i in 1..60) {
            val now = Offset(down.x + 40f * density * i / 60f, down.y)
            val (x, y) = fingerTravel(down, now, density)
            g.update(x, y, i / 60.0)
        }
        assertEquals(5.0, g.delta, 0.3)
    }
}
