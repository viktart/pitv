package tv.pitv.app.media

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class RemoteVolumeTest {
    @Test fun volumeKeysStepTheHubByFivePercent() {
        assertEquals(5, volumeStepFor(1))
        assertEquals(-5, volumeStepFor(-1))
        assertNull(volumeStepFor(0))
        assertEquals(5, volumeStepFor(100))
    }

    @Test fun anAbsoluteVolumeIsClampedToTheRange() {
        assertEquals(0, clampVolume(-4))
        assertEquals(40, clampVolume(40))
        assertEquals(100, clampVolume(250))
    }
}
