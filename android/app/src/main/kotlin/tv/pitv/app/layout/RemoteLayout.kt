package tv.pitv.app.layout

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import tv.pitv.app.KeyValue
import tv.pitv.app.SharedPrefsKv

/** The app's selectable layouts. [Classic] is the original tab bar, kept as a baseline while the others are compared. */
enum class RemoteLayout(val id: String, val title: String, val summary: String, val shortSummary: String) {
    Classic("classic", "Classic", "The original tabs: Remote, Trackpad, Apps, Actions, Settings.", "Remote, Trackpad, Apps, Actions"),
    OneRemote(
        "a",
        "One remote",
        "Everything on one screen. D-pad, touch and trackpad share one surface.",
        "Everything on one screen",
    ),
    Adaptive("b", "Adaptive", "Follows the TV: launcher, player or browser each get their own controls.", "Follows what the TV shows"),
    ControlCenter("c", "Control center", "Remote, Trackpad and Home tabs with a mini player and TV tiles.", "Remote, Trackpad, Home"),
    AdaptiveCenter(
        "d",
        "Adaptive center",
        "Follows the TV like Adaptive. Apps, actions, TV power, keyboard and the control center stay one tap away.",
        "Follows the TV, all controls near",
    ),
    ;

    companion object {
        /** The redesign concepts, in the order the launcher shortcuts list them. */
        val concepts = listOf(OneRemote, Adaptive, ControlCenter, AdaptiveCenter)

        fun fromId(id: String): RemoteLayout? = entries.firstOrNull { it.id == id }

        /** Parses a launch extra or shortcut value: "a", "one-remote", "Control Center", "classic", ... */
        fun parse(argument: String): RemoteLayout? =
            when (argument.lowercase().filter { it.isLetterOrDigit() }) {
                "classic", "0" -> Classic
                "a", "1", "oneremote", "one" -> OneRemote
                "b", "2", "adaptive" -> Adaptive
                "c", "3", "controlcenter", "control" -> ControlCenter
                "d", "4", "adaptivecenter" -> AdaptiveCenter
                else -> null
            }
    }
}

/** The current layout, persisted. One instance per process ([shared]) serves the UI, launcher shortcuts and the action activity. */
class LayoutStore(
    private val kv: KeyValue,
    private val onChange: (RemoteLayout) -> Unit = {},
) {
    private val _layout = MutableStateFlow(kv.getString(KEY)?.let(RemoteLayout::fromId) ?: DEFAULT)
    val layout: StateFlow<RemoteLayout> = _layout

    /** Chooses a layout and remembers it. */
    fun set(value: RemoteLayout) {
        if (value == _layout.value) return
        _layout.value = value
        kv.putString(KEY, value.id)
        onChange(value)
    }

    /** Shows [value] for this launch only (tests and screenshots); choosing a layout in the app saves it as usual. */
    fun useForThisLaunch(value: RemoteLayout) {
        _layout.value = value
    }

    companion object {
        const val KEY = "remoteLayout"
        val DEFAULT = RemoteLayout.OneRemote

        @Volatile private var instance: LayoutStore? = null

        /** Drops the process-wide instance so the next [shared] re-reads storage (tests). */
        fun reset() {
            synchronized(this) { instance = null }
        }

        fun shared(context: Context): LayoutStore =
            instance ?: synchronized(this) {
                instance ?: LayoutStore(SharedPrefsKv(context)) { LayoutShortcuts.refresh(context.applicationContext, it) }.also { instance = it }
            }
    }
}
