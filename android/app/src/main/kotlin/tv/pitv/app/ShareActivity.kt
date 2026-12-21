package tv.pitv.app

import android.content.Intent
import android.os.Bundle
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.Row
import androidx.compose.material3.Checkbox
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Alignment
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilledTonalButton
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.height
import androidx.compose.ui.platform.testTag
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.launch
import tv.pitv.core.PlayMode
import tv.pitv.core.ShareOutcome
import tv.pitv.core.HubHttp
import tv.pitv.core.Pinning
import tv.pitv.core.ShareService
import tv.pitv.core.defaultOkHttp
import tv.pitv.core.ShareChoice
import tv.pitv.core.ShareChoices
import tv.pitv.core.ShareUrl

/**
 * "Send to Pi TV": translucent dialog over the source app; reuses :core and the app's SecureStore.
 * The buttons come from the hub (E13-S10): "Open in YouTube" first for YouTube links, else Play now, Add to queue, Open in browser.
 */
class ShareActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val url = intent.getStringExtra(Intent.EXTRA_TEXT)?.let(ShareUrl::extract)
        val store = SecureStore(this)
        val hubs = store.hubs().ifEmpty { listOfNotNull(store.hub()) }
        setContent {
            MaterialTheme(colorScheme = darkColorScheme()) {
                var state by remember { mutableStateOf<String?>(null) }
                var always by remember { mutableStateOf(false) }
                var chosenId by remember { mutableStateOf(hubs.firstOrNull()?.id) }
                val hub = hubs.firstOrNull { it.id == chosenId }
                /** null until the hub answered or [ShareService.OPTIONS_WAIT_MS] passed; then [ShareChoices.make] (the classic three when it did not answer). */
                var choices by remember { mutableStateOf<List<ShareChoice>?>(null) }
                fun send(mode: PlayMode, app: String? = null) {
                    if (always) store.shareMode = mode.name.lowercase()
                    if (url == null || hub == null) { state = "Pair the Pi TV app first"; return }
                    state = "Sending…"
                    lifecycleScope.launch {
                        when (val out = ShareService().send(url, mode, store.token(hub.id), hub.httpBase, app = app) { b, t, r -> HubHttp(b, t, Pinning.pinnedClient(defaultOkHttp(), hub.tlsFingerprint)).play(r) }) {
                            is ShareOutcome.Sent -> {
                                store.markUsed(hub.id); Toast.makeText(this@ShareActivity, "Sent to ${hub.name}", Toast.LENGTH_SHORT).show(); finish() }
                            ShareOutcome.NeedsRepair -> state = "Re-pair in the Pi TV app"
                            ShareOutcome.Unreachable -> state = "Can't reach the TV. Is it on the same Wi-Fi?"
                            is ShareOutcome.Rejected -> state = out.message
                        }
                    }
                }
                val oneTap = store.shareMode?.let { m -> PlayMode.entries.firstOrNull { it.name.lowercase() == m } }
                LaunchedEffect(Unit) {
                    oneTap?.let { if (url != null && hub != null) send(it) }  // one tap: nothing to choose, nothing to wait for
                }
                LaunchedEffect(chosenId) {
                    if (oneTap != null && url != null && hub != null) return@LaunchedEffect
                    choices = null
                    choices =
                        if (url == null || hub == null) {
                            ShareChoices.classic
                        } else {
                            val pinned = Pinning.pinnedClient(defaultOkHttp(), hub.tlsFingerprint)
                            ShareChoices.make(
                                ShareService().options(url, store.token(hub.id), hub.httpBase, onFailure = { why -> android.util.Log.w("pitv-share", "no hub options: $why") }) { b, t, u -> HubHttp(b, t, pinned, requestTimeoutMs = ShareService.OPTIONS_WAIT_MS).playOptions(u) },
                            )
                        }
                }
                Surface(shape = MaterialTheme.shapes.extraLarge, tonalElevation = 6.dp) {
                    Column(Modifier.padding(24.dp).fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        Text(hub?.name?.let { "Send to $it" } ?: "Send to Pi TV", style = MaterialTheme.typography.titleLarge)
                        if (hubs.size > 1) {
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                hubs.forEach { h -> androidx.compose.material3.FilterChip(h.id == chosenId, { chosenId = h.id }, { Text(h.name) }) }
                            }
                        }
                        if (url == null) Text("No link found", color = MaterialTheme.colorScheme.error)
                        val b = Modifier.fillMaxWidth().heightIn(min = 48.dp)
                        val shown = choices
                        if (shown == null) {
                            // Room for the buttons, so they do not jump when the hub's list arrives.
                            Box(Modifier.fillMaxWidth().height((3 * 48 + 2 * 10).dp).testTag("share-choices-loading"), contentAlignment = Alignment.Center) {
                                CircularProgressIndicator()
                            }
                        } else {
                            shown.forEachIndexed { i, c ->
                                val m = b.testTag("share-choice-$i")
                                if (i == 0) Button({ send(c.mode, c.app) }, m) { Text(c.label) } else FilledTonalButton({ send(c.mode, c.app) }, m) { Text(c.label) }
                            }
                        }
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Checkbox(always, { always = it })
                            Text("Always use this")
                        }
                        state?.let { Text(it) }
                        TextButton({ finish() }) { Text("Cancel") }
                    }
                }
            }
        }
    }
}
