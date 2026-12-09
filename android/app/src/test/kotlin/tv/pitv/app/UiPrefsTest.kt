package tv.pitv.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import tv.pitv.app.layout.MemoryKv

class UiPrefsTest {
    @Test fun `phone volume keys control the TV by default`() {
        assertTrue(UiPrefs(MemoryKv()).hardwareVolume.value)
    }

    @Test fun `the volume key switch is stored and read back`() {
        val kv = MemoryKv()
        val prefs = UiPrefs(kv)
        prefs.setHardwareVolume(false)
        assertFalse(prefs.hardwareVolume.value)
        assertFalse(UiPrefs(kv).hardwareVolume.value)
    }

    @Test fun `defaults match the iOS app`() {
        val prefs = UiPrefs(MemoryKv())
        assertEquals(1f, prefs.sensitivity.value)
        assertEquals(1f, prefs.scrollSpeed.value)
        assertTrue(prefs.naturalScroll.value)
        assertEquals("buttons", prefs.dpadMode.value)
        assertEquals("dpad", prefs.surfaceMode.value)
        assertEquals("live", prefs.keyboardMode.value)
    }
}
