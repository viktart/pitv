package tv.pitv.app

import android.content.Intent
import android.os.Bundle
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.launch
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import tv.pitv.app.layout.LayoutStore
import tv.pitv.app.layout.RemoteLayout
import tv.pitv.core.OkHttpTransport
import tv.pitv.core.OneShotException
import tv.pitv.core.PlayMode
import tv.pitv.core.Pinning
import tv.pitv.core.ShareOutcome
import tv.pitv.core.ShareService
import tv.pitv.core.ShareUrl
import tv.pitv.core.defaultOkHttp
import tv.pitv.core.oneShot

/**
 * Headless actions for shortcuts and automations (the Android counterpart of the iOS Siri Shortcuts, FR-APP-10):
 * play/pause, Pi TV home, send a URL, set the layout. No UI: it talks to the hub the app used last over a short-lived
 * connection, shows a toast with the result (or what went wrong) and finishes. Pin Play/Pause and Home to the home
 * screen from Settings, or call the actions from Assistant routines and automation apps.
 */
class ActionActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val action = intent.action
        lifecycleScope.launch {
            val message =
                try {
                    perform(action)
                } catch (e: OneShotException) {
                    e.message
                } catch (_: Exception) {
                    OneShotException.Unreachable().message
                }
            Toast.makeText(this@ActionActivity, message, Toast.LENGTH_SHORT).show()
            finish()
        }
    }

    private suspend fun perform(action: String?): String? {
        if (action == ACTION_SET_LAYOUT) {
            val layout = intent.getStringExtra(EXTRA_LAYOUT)?.let(RemoteLayout::parse) ?: return "Unknown layout"
            LayoutStore.shared(this).set(layout)
            return "Layout: ${layout.title}"
        }
        val store = SecureStore(this)
        val hub = store.hub() ?: store.hubs().firstOrNull() ?: throw OneShotException.NotPaired()
        val token = store.token(hub.id)
        val transport = OkHttpTransport(Pinning.pinnedClient(defaultOkHttp(), hub.tlsFingerprint))
        return when (action) {
            ACTION_PLAY_PAUSE -> {
                try {
                    oneShot(transport, hub.wsUrl, token, "playback", buildJsonObject { put("op", "toggle") })
                } catch (_: OneShotException.Hub) {
                    // Nothing loaded in the player: send the media key instead (YouTube in a browser, etc.).
                    oneShot(transport, hub.wsUrl, token, "key", buildJsonObject { put("key", "playpause") })
                }
                "Play/Pause sent to ${hub.name}"
            }
            ACTION_HOME -> {
                oneShot(transport, hub.wsUrl, token, "nav", buildJsonObject { put("to", "home") })
                "${hub.name}: home"
            }
            ACTION_SEND_URL -> {
                val url = (intent.getStringExtra(EXTRA_URL) ?: intent.getStringExtra(Intent.EXTRA_TEXT))?.let(ShareUrl::extract) ?: return "No link found"
                val mode = intent.getStringExtra(EXTRA_MODE)?.let { m -> PlayMode.entries.firstOrNull { it.name.equals(m, ignoreCase = true) } } ?: PlayMode.Now
                when (val out = ShareService().send(url, mode, token, hub.httpBase)) {
                    is ShareOutcome.Sent -> "Sent to ${hub.name}"
                    ShareOutcome.NeedsRepair -> throw OneShotException.Revoked()
                    ShareOutcome.Unreachable -> throw OneShotException.Unreachable()
                    is ShareOutcome.Rejected -> throw OneShotException.Hub(out.message)
                }
            }
            else -> "Unknown action"
        }
    }

    companion object {
        const val ACTION_PLAY_PAUSE = "tv.pitv.app.action.PLAY_PAUSE"
        const val ACTION_HOME = "tv.pitv.app.action.HOME"
        const val ACTION_SEND_URL = "tv.pitv.app.action.SEND_URL"
        const val ACTION_SET_LAYOUT = "tv.pitv.app.action.SET_LAYOUT"
        const val EXTRA_URL = "tv.pitv.app.extra.URL"
        const val EXTRA_MODE = "tv.pitv.app.extra.MODE"
        const val EXTRA_LAYOUT = "tv.pitv.app.extra.LAYOUT"
    }
}
