package tv.pitv.app

import android.content.SharedPreferences
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class TestIsolationTest {
    @Test fun `test launches move the real preferences aside and a normal start puts them back`() {
        val prefs = MemoryPrefs()
        val backup = MemoryPrefs()
        val iso = TestIsolation(prefs, backup)
        prefs.edit().putString("hubs", "[owner's hub]").putString("token.h1", "encrypted").putBoolean("haptics", false)
            .putFloat("sensitivity", 1.5f).putStringSet("set", setOf("a")).commit()
        assertFalse("nothing to restore before a test launch", iso.restoreAfterTests())

        iso.enterTestLaunch()
        assertTrue("a test launch starts clean", prefs.all.isEmpty())
        prefs.edit().putString("hubs", "[uitest hub]").commit()
        iso.enterTestLaunch() // a second test launch must not save the test's state over the owner's
        prefs.edit().putString("hubs", "[uitest hub 2]").putString("token.uitest-hub", "t").commit()

        assertTrue(iso.restoreAfterTests())
        assertEquals("[owner's hub]", prefs.getString("hubs", null))
        assertEquals("encrypted", prefs.getString("token.h1", null))
        assertNull("test state is gone", prefs.getString("token.uitest-hub", null))
        assertFalse(prefs.getBoolean("haptics", true))
        assertEquals(1.5f, prefs.getFloat("sensitivity", 0f))
        assertEquals(setOf("a"), prefs.getStringSet("set", null))
        assertEquals(5, prefs.all.size)
        assertFalse("restored once, then forgotten", iso.restoreAfterTests())
    }
}

/** In-memory [SharedPreferences] for JVM tests. */
private class MemoryPrefs : SharedPreferences {
    private val map = mutableMapOf<String, Any?>()

    override fun getAll(): MutableMap<String, *> = map.toMutableMap()

    override fun getString(
        key: String,
        defValue: String?,
    ) = map[key] as? String ?: defValue

    @Suppress("UNCHECKED_CAST")
    override fun getStringSet(
        key: String,
        defValues: MutableSet<String>?,
    ) = (map[key] as? Set<String>)?.toMutableSet() ?: defValues

    override fun getInt(
        key: String,
        defValue: Int,
    ) = map[key] as? Int ?: defValue

    override fun getLong(
        key: String,
        defValue: Long,
    ) = map[key] as? Long ?: defValue

    override fun getFloat(
        key: String,
        defValue: Float,
    ) = map[key] as? Float ?: defValue

    override fun getBoolean(
        key: String,
        defValue: Boolean,
    ) = map[key] as? Boolean ?: defValue

    override fun contains(key: String) = key in map

    override fun edit(): SharedPreferences.Editor = Editor()

    override fun registerOnSharedPreferenceChangeListener(listener: SharedPreferences.OnSharedPreferenceChangeListener) = Unit

    override fun unregisterOnSharedPreferenceChangeListener(listener: SharedPreferences.OnSharedPreferenceChangeListener) = Unit

    private inner class Editor : SharedPreferences.Editor {
        private val puts = mutableMapOf<String, Any?>()
        private val removes = mutableSetOf<String>()
        private var clear = false

        override fun putString(
            key: String,
            value: String?,
        ) = apply { puts[key] = value }

        override fun putStringSet(
            key: String,
            values: MutableSet<String>?,
        ) = apply { puts[key] = values?.toSet() }

        override fun putInt(
            key: String,
            value: Int,
        ) = apply { puts[key] = value }

        override fun putLong(
            key: String,
            value: Long,
        ) = apply { puts[key] = value }

        override fun putFloat(
            key: String,
            value: Float,
        ) = apply { puts[key] = value }

        override fun putBoolean(
            key: String,
            value: Boolean,
        ) = apply { puts[key] = value }

        override fun remove(key: String) = apply { removes += key }

        override fun clear() = apply { clear = true }

        override fun commit(): Boolean {
            if (clear) map.clear()
            removes.forEach(map::remove)
            puts.forEach { (k, v) -> if (v == null) map.remove(k) else map[k] = v }
            return true
        }

        override fun apply() {
            commit()
        }
    }
}
