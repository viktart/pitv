package tv.pitv.app

import android.content.Context
import android.content.SharedPreferences
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

/** The little storage the UI preferences need, so they can be tested without Android. */
interface KeyValue {
    fun getString(key: String): String?

    fun putString(
        key: String,
        value: String?,
    )

    fun getBoolean(
        key: String,
        default: Boolean,
    ): Boolean

    fun putBoolean(
        key: String,
        value: Boolean,
    )

    fun getFloat(
        key: String,
        default: Float,
    ): Float

    fun putFloat(
        key: String,
        value: Float,
    )
}

/** [KeyValue] over the same `pitv` SharedPreferences file [SecureStore] uses. */
class SharedPrefsKv(private val prefs: SharedPreferences) : KeyValue {
    constructor(context: Context) : this(context.applicationContext.getSharedPreferences("pitv", Context.MODE_PRIVATE))

    override fun getString(key: String): String? = prefs.getString(key, null)

    override fun putString(
        key: String,
        value: String?,
    ) = prefs.edit().apply { if (value == null) remove(key) else putString(key, value) }.apply()

    override fun getBoolean(
        key: String,
        default: Boolean,
    ) = prefs.getBoolean(key, default)

    override fun putBoolean(
        key: String,
        value: Boolean,
    ) = prefs.edit().putBoolean(key, value).apply()

    override fun getFloat(
        key: String,
        default: Float,
    ) = prefs.getFloat(key, default)

    override fun putFloat(
        key: String,
        value: Float,
    ) = prefs.edit().putFloat(key, value).apply()
}

/** Remote and trackpad preferences (the same ones the iOS app keeps), observable from Compose. */
class UiPrefs(private val kv: KeyValue) {
    private val _sensitivity = MutableStateFlow(kv.getFloat("sensitivity", 1f))
    private val _scrollSpeed = MutableStateFlow(kv.getFloat("scrollSpeed", 1f))
    private val _naturalScroll = MutableStateFlow(kv.getBoolean("naturalScroll", true))
    private val _haptics = MutableStateFlow(kv.getBoolean("haptics", true))
    private val _hardwareVolume = MutableStateFlow(kv.getBoolean("hardwareVolume", true))
    private val _mediaNotification = MutableStateFlow(kv.getBoolean("mediaNotification", true))
    private val _dpadMode = MutableStateFlow(kv.getString("dpadMode") ?: "buttons")
    private val _surfaceMode = MutableStateFlow(kv.getString("surfaceMode") ?: "dpad")
    private val _keyboardMode = MutableStateFlow(kv.getString("keyboardMode") ?: "live")

    val sensitivity: StateFlow<Float> = _sensitivity
    val scrollSpeed: StateFlow<Float> = _scrollSpeed
    val naturalScroll: StateFlow<Boolean> = _naturalScroll
    val haptics: StateFlow<Boolean> = _haptics

    /** While the app is open and connected, the phone's volume keys change the TV's volume (FR-CTRL-02). */
    val hardwareVolume: StateFlow<Boolean> = _hardwareVolume

    /** An ongoing notification with play/pause and ±10 s while something plays on the TV (FR-APP-09). */
    val mediaNotification: StateFlow<Boolean> = _mediaNotification

    /** Android's notification permission is asked for once, when the notification would first appear. */
    var askedNotificationPermission: Boolean
        get() = kv.getBoolean("askedNotificationPermission", false)
        set(v) = kv.putBoolean("askedNotificationPermission", v)

    /** "buttons" or "swipe": the D-pad style outside One remote. */
    val dpadMode: StateFlow<String> = _dpadMode

    /** One remote's control surface: "dpad", "touch" or "trackpad". */
    val surfaceMode: StateFlow<String> = _surfaceMode

    /** "live" or "compose". */
    val keyboardMode: StateFlow<String> = _keyboardMode

    fun setSensitivity(v: Float) = set(_sensitivity, "sensitivity", v) { kv.putFloat(it, v) }

    fun setScrollSpeed(v: Float) = set(_scrollSpeed, "scrollSpeed", v) { kv.putFloat(it, v) }

    fun setNaturalScroll(v: Boolean) = set(_naturalScroll, "naturalScroll", v) { kv.putBoolean(it, v) }

    fun setHaptics(v: Boolean) = set(_haptics, "haptics", v) { kv.putBoolean(it, v) }

    fun setHardwareVolume(v: Boolean) = set(_hardwareVolume, "hardwareVolume", v) { kv.putBoolean(it, v) }

    fun setMediaNotification(v: Boolean) = set(_mediaNotification, "mediaNotification", v) { kv.putBoolean(it, v) }

    fun setDpadMode(v: String) = set(_dpadMode, "dpadMode", v) { kv.putString(it, v) }

    fun setSurfaceMode(v: String) = set(_surfaceMode, "surfaceMode", v) { kv.putString(it, v) }

    fun setKeyboardMode(v: String) = set(_keyboardMode, "keyboardMode", v) { kv.putString(it, v) }

    private inline fun <T> set(
        flow: MutableStateFlow<T>,
        key: String,
        value: T,
        write: (String) -> Unit,
    ) {
        flow.value = value
        write(key)
    }
}
