package tv.pitv.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class SavedHubTest {
    @Test fun roundTrips() {
        val h = SavedHub("abc", "Living room", "192.168.1.9", 8765)
        assertEquals(h, SavedHub.parse(h.encode()))
    }

    @Test fun badPortFallsBackToDefault() {
        assertEquals(8765, SavedHub.parse("a|b|c|nope")?.port)
    }

    @Test fun malformedIsNull() {
        assertNull(SavedHub.parse("only|three|parts"))
        assertNull(SavedHub.parse(""))
    }
}

class PositionTest {
    @Test fun advancesWhilePlayingAndClamps() {
        assertEquals(13.0, estimatePosition(10.0, 0, 2000, 1.5, true, 100.0), 0.001)
        assertEquals(10.0, estimatePosition(10.0, 0, 5000, 1.0, false, 100.0), 0.001)
        assertEquals(100.0, estimatePosition(99.0, 0, 5000, 1.0, true, 100.0), 0.001)
    }

    @Test fun formatsTimes() {
        assertEquals("1:05", formatTime(65.0))
        assertEquals("1:01:01", formatTime(3661.0))
    }

    @Test fun pinnedHubRoundTripsAndUsesTls() {
        val h = SavedHub("abc", "TV", "192.168.1.9", 8765, "aa:bb")
        assertEquals(h, SavedHub.parse(h.encode()))
        assertEquals("wss://192.168.1.9:8765/api/v1/ws", h.wsUrl)
        assertEquals("http://192.168.1.9:8765", h.copy(tlsFingerprint = null).httpBase)
        assertEquals(null, SavedHub.parse("abc|TV|192.168.1.9|8765")?.tlsFingerprint)
    }
}
