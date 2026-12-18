package tv.pitv.app

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

data class SavedHub(val id: String, val name: String, val host: String, val port: Int, val tlsFingerprint: String? = null) {
    /** Old four-field form when not pinned, so records written by earlier versions keep round-tripping. */
    fun encode() = "$id|$name|$host|$port" + (tlsFingerprint?.let { "|$it" } ?: "")

    val httpBase get() = "${if (tlsFingerprint == null) "http" else "https"}://$host:$port"
    val wsUrl get() = "${if (tlsFingerprint == null) "ws" else "wss"}://$host:$port/api/v1/ws"

    companion object {
        /** Inverse of [encode]; null for malformed input. Names may not contain '|'. */
        fun parse(raw: String): SavedHub? = raw.split("|").takeIf { it.size == 4 || it.size == 5 }
            ?.let { SavedHub(it[0], it[1], it[2], it[3].toIntOrNull() ?: 8765, it.getOrNull(4)) }
    }
}

/** Hub list in SharedPreferences; the token is AES-GCM encrypted with an Android Keystore key (never plaintext on disk). */
class SecureStore(context: Context) {
    private val appContext = context.applicationContext
    private val prefs = context.getSharedPreferences("pitv", Context.MODE_PRIVATE)

    private fun key(): SecretKey {
        val ks = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (ks.getKey(ALIAS, null) as? SecretKey)?.let { return it }
        val gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        gen.init(
            KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build(),
        )
        return gen.generateKey()
    }

    fun saveToken(hubId: String, token: String) {
        val c = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.ENCRYPT_MODE, key()) }
        val blob = c.iv + c.doFinal(token.toByteArray())
        prefs.edit().putString("token.$hubId", Base64.encodeToString(blob, Base64.NO_WRAP)).apply()
    }

    fun token(hubId: String): String? {
        val blob = prefs.getString("token.$hubId", null)?.let { Base64.decode(it, Base64.NO_WRAP) } ?: return null
        return runCatching {
            val c = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, blob, 0, 12)) }
            String(c.doFinal(blob, 12, blob.size - 12))
        }.getOrNull()
    }

    fun saveHub(h: SavedHub) {
        val raw = h.encode()
        val others = hubs().filter { it.id != h.id }.map { it.encode() }
        prefs.edit().putString("hub", raw).putStringSet("hubs", (others + raw).toSet()).putLong("used.${h.id}", System.currentTimeMillis()).apply()
        publishShareShortcut(h)
    }

    /** Direct-share row entry for the last used hub (E11-S04). */
    private fun publishShareShortcut(h: SavedHub) {
        runCatching {
            val ctx = appContext
            val shortcut = androidx.core.content.pm.ShortcutInfoCompat.Builder(ctx, "hub-${h.id}")
                .setShortLabel(h.name)
                .setLongLabel("Send to ${h.name}")
                .setCategories(setOf("tv.pitv.app.category.SEND_TO_HUB"))
                .setIntent(android.content.Intent(android.content.Intent.ACTION_SEND).setClassName(ctx, "tv.pitv.app.ShareActivity").setType("text/plain"))
                .setLongLived(true)
                .build()
            androidx.core.content.pm.ShortcutManagerCompat.pushDynamicShortcut(ctx, shortcut)
        }
    }

    /** All paired hubs, most recently used first (the share sheet shows a picker when there are several). */
    fun hubs(): List<SavedHub> = (prefs.getStringSet("hubs", emptySet()) ?: emptySet())
        .mapNotNull(::parseHub)
        .sortedByDescending { prefs.getLong("used.${it.id}", 0) }

    private fun parseHub(raw: String): SavedHub? = SavedHub.parse(raw)

    fun markUsed(id: String) { prefs.edit().putLong("used.$id", System.currentTimeMillis()).apply() }

    fun hub(): SavedHub? = prefs.getString("hub", null)?.let(::parseHub)

    /** Default share mode ("now", "queue", "browser") for one-tap sharing; null = always ask. */
    var shareMode: String?
        get() = prefs.getString("shareMode", null)
        set(v) { prefs.edit().apply { if (v == null) remove("shareMode") else putString("shareMode", v) }.apply() }

    /** The infrared code set for a hub (a `TvIrSet` as JSON), cached so the Power tile works while the hub is offline. */
    fun irSet(hubId: String): String? = prefs.getString("ir.$hubId", null)

    fun setIrSet(
        hubId: String,
        json: String?,
    ) {
        prefs.edit().apply { if (json == null) remove("ir.$hubId") else putString("ir.$hubId", json) }.apply()
    }

    var haptics: Boolean
        get() = prefs.getBoolean("haptics", true)
        set(v) { prefs.edit().putBoolean("haptics", v).apply() }

    fun forget() {
        hub()?.let { h ->
            prefs.edit().remove("token.${h.id}").putStringSet("hubs", hubs().filter { it.id != h.id }.map { it.encode() }.toSet()).apply()
        }
        prefs.edit().remove("hub").apply()
    }

    private companion object { const val ALIAS = "pitv-token" }
}
