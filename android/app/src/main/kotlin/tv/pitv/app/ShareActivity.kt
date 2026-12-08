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
import tv.pitv.core.ShareUrl

/** "Send to Pi TV": translucent dialog over the source app; reuses :core and the app's SecureStore. */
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
                fun send(mode: PlayMode) {
                    if (always) store.shareMode = mode.name.lowercase()
                    if (url == null || hub == null) { state = "Pair the Pi TV app first"; return }
                    state = "Sending…"
                    lifecycleScope.launch {
                        when (val out = ShareService().send(url, mode, store.token(hub.id), hub.httpBase) { b, t, r -> HubHttp(b, t, Pinning.pinnedClient(defaultOkHttp(), hub.tlsFingerprint)).play(r) }) {
                            is ShareOutcome.Sent -> {
                                store.markUsed(hub.id); Toast.makeText(this@ShareActivity, "Sent to ${hub.name}", Toast.LENGTH_SHORT).show(); finish() }
                            ShareOutcome.NeedsRepair -> state = "Re-pair in the Pi TV app"
                            ShareOutcome.Unreachable -> state = "Can't reach the TV. Is it on the same Wi-Fi?"
                            is ShareOutcome.Rejected -> state = out.message
                        }
                    }
                }
                LaunchedEffect(Unit) {
                    store.shareMode?.let { m -> PlayMode.entries.firstOrNull { it.name.lowercase() == m }?.let { if (url != null && hub != null) send(it) } }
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
                        Button({ send(PlayMode.Now) }, b) { Text("Play now") }
                        Button({ send(PlayMode.Queue) }, b) { Text("Add to queue") }
                        Button({ send(PlayMode.Browser) }, b) { Text("Open in browser") }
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
