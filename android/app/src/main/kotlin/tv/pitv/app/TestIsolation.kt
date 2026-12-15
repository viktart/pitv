package tv.pitv.app

import android.app.Application
import android.content.Context
import android.content.SharedPreferences

/**
 * Keeps instrumented test launches from damaging a real install (E17-S01).
 *
 * The real-device suite runs on the owner's daily phone. A test launch has to start clean, but the `pitv` preferences hold
 * the owner's paired hubs, their encrypted tokens and UI choices. So the first test launch copies them aside and clears
 * them; the next normal start of the process ([PiTvApplication], whatever the entry point: launcher, share sheet,
 * notification, shortcut) copies them back exactly. The Keystore key that encrypts the tokens is never touched.
 */
class TestIsolation(
    private val prefs: SharedPreferences,
    private val backup: SharedPreferences,
) {
    val hasBackup get() = backup.getBoolean(SAVED, false)

    /** Test launch: keep the first copy of the real preferences (never overwrite it with test state), then start clean. */
    fun enterTestLaunch() {
        if (!hasBackup) {
            val e = backup.edit().clear()
            copy(prefs.all, e)
            e.putBoolean(SAVED, true).commit()
        }
        prefs.edit().clear().commit()
    }

    /** Normal start: if a test run left the real preferences aside, put them back and forget the copy. */
    fun restoreAfterTests(): Boolean {
        if (!hasBackup) return false
        val e = prefs.edit().clear()
        copy(backup.all.filterKeys { it != SAVED }, e)
        e.commit()
        backup.edit().clear().commit()
        return true
    }

    private fun copy(
        from: Map<String, *>,
        to: SharedPreferences.Editor,
    ) {
        for ((k, v) in from) {
            when (v) {
                is String -> to.putString(k, v)
                is Boolean -> to.putBoolean(k, v)
                is Int -> to.putInt(k, v)
                is Long -> to.putLong(k, v)
                is Float -> to.putFloat(k, v)
                is Set<*> -> to.putStringSet(k, v.filterIsInstance<String>().toSet())
            }
        }
    }

    companion object {
        private const val SAVED = "\u0000uitest.saved"

        fun of(context: Context) =
            TestIsolation(
                context.applicationContext.getSharedPreferences("pitv", Context.MODE_PRIVATE),
                context.applicationContext.getSharedPreferences("pitv.uitest-backup", Context.MODE_PRIVATE),
            )
    }
}

/** Restores preferences a test run moved aside, before any screen, service or share target reads them. */
class PiTvApplication : Application() {
    override fun onCreate() {
        super.onCreate()
        TestIsolation.of(this).restoreAfterTests()
    }
}
