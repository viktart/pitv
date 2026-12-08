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
