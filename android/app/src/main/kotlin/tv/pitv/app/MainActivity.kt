package tv.pitv.app

import android.Manifest
import android.content.Intent
import android.content.pm.ApplicationInfo
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.view.KeyEvent
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewmodel.compose.viewModel
import tv.pitv.app.layout.LayoutShortcuts
import tv.pitv.app.layout.LayoutStore
import tv.pitv.app.layout.RemoteLayout
import tv.pitv.app.media.shouldShowMediaNotification
import tv.pitv.core.Compatibility

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        if (savedInstanceState == null) applyTestExtras()
        applyLayoutAction(intent)
        // Register the launcher shortcuts now, not only when the layout changes, so they exist on a fresh install.
        LayoutShortcuts.refresh(applicationContext, LayoutStore.shared(this).layout.value)
        setContent { PiTvTheme { Root() } }
    }

    /**
     * While connected, the phone's volume keys step the TV's volume by 5 instead of the phone's (E10-S08, FR-CTRL-02).
     * Anything else, including the keys while offline or with the switch off, keeps the system behaviour.
     */
    override fun onKeyDown(
        keyCode: Int,
        event: KeyEvent,
    ): Boolean {
        val delta =
            when (keyCode) {
                KeyEvent.KEYCODE_VOLUME_UP -> VOLUME_KEY_STEP
                KeyEvent.KEYCODE_VOLUME_DOWN -> -VOLUME_KEY_STEP
                else -> return super.onKeyDown(keyCode, event)
            }
        val model = ViewModelProvider(this)[AppModel::class.java]
        if (!model.ui.hardwareVolume.value || model.link.value != Link.Connected) return super.onKeyDown(keyCode, event)
        model.volume("step", delta)
        return true
    }

    override fun onKeyUp(
        keyCode: Int,
        event: KeyEvent,
    ): Boolean {
        val model = ViewModelProvider(this)[AppModel::class.java]
        val ours = keyCode == KeyEvent.KEYCODE_VOLUME_UP || keyCode == KeyEvent.KEYCODE_VOLUME_DOWN
        // Swallow the release of a key press we handled, so the system does not show its own volume panel.
        if (ours && model.ui.hardwareVolume.value && model.link.value == Link.Connected) return true
        return super.onKeyUp(keyCode, event)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        applyLayoutAction(intent)
    }

    /** A launcher shortcut ("Control center", ...) arrives as an intent that names a layout. */
    private fun applyLayoutAction(intent: Intent) {
        if (intent.action != LayoutShortcuts.ACTION_SET_LAYOUT) return
        intent.getStringExtra(LayoutShortcuts.EXTRA_LAYOUT)?.let(RemoteLayout::parse)?.let { LayoutStore.shared(this).set(it) }
    }

    /**
     * Instrumented tests start the app already paired with a hub (`uitest_host`, `uitest_port`, `uitest_token`) or unpaired
     * (`uitest_fresh`), and pick a layout for that launch (`uitest_layout`). Honoured only by debuggable builds: otherwise
     * any app could repoint an installed Pi TV app at a hub of its choosing.
     */
    private fun applyTestExtras() {
        if (applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE == 0) return
        val fresh = intent.getBooleanExtra(EXTRA_TEST_FRESH, false)
        val host = intent.getStringExtra(EXTRA_TEST_HOST)
        val token = intent.getStringExtra(EXTRA_TEST_TOKEN)
        if (!fresh && (host == null || token == null)) return
        // Tests also run on the owner's real phone (E17): the real preferences (paired hubs, tokens, UI choices) are moved
        // aside, not deleted, and PiTvApplication puts them back on the next normal start.
        TestIsolation.of(this).enterTestLaunch()
        LayoutStore.reset()
        // A permission dialog over the app would break the UI tests.
        UiPrefs(SharedPrefsKv(this)).askedNotificationPermission = true
        intent.getStringExtra(EXTRA_TEST_LAYOUT)?.let(RemoteLayout::parse)?.let { LayoutStore.shared(this).useForThisLaunch(it) }
        // Fresh: start unpaired, so the test walks discovery and pairing itself.
        if (fresh || host == null || token == null) return
        val model = ViewModelProvider(this)[AppModel::class.java]
        if (intent.getBooleanExtra(EXTRA_TEST_IR, false)) model.irTransmitter = TestIr.transmitter
        model.useTestHub(host, intent.getIntExtra(EXTRA_TEST_PORT, 8765), token)
    }

    companion object {
        private const val VOLUME_KEY_STEP = 5
        const val EXTRA_TEST_HOST = "uitest_host"
        const val EXTRA_TEST_PORT = "uitest_port"
        const val EXTRA_TEST_TOKEN = "uitest_token"
        const val EXTRA_TEST_LAYOUT = "uitest_layout"
        const val EXTRA_TEST_FRESH = "uitest_fresh"
        const val EXTRA_TEST_IR = "uitest_ir"
    }
}

@Composable
fun Root(vm: AppModel = viewModel()) {
    val hub by vm.hub.collectAsState()
    val adding by vm.addingHub.collectAsState()
    val layout by vm.layouts.layout.collectAsState()
    val notice by vm.notice.collectAsState()
    val revoked by vm.revokedNotice.collectAsState()
    val incompatible by vm.incompatible.collectAsState()
    val router = remember { Router() }
    val view = LocalView.current
    val haptics = remember(view) { Haptics(view) { vm.ui.haptics.value } }
    val snackbar = remember { SnackbarHostState() }
    // Ask for Android 13's notification permission once, the first time the playback notification would appear.
    val link by vm.link.collectAsState()
    val playback by vm.playback.collectAsState()
    val mediaNotification by vm.ui.mediaNotification.collectAsState()
    val askNotifications = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {}
    val context = LocalContext.current
    LaunchedEffect(shouldShowMediaNotification(mediaNotification, link, playback)) {
        val needed =
            shouldShowMediaNotification(mediaNotification, link, playback) &&
                Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
                !vm.ui.askedNotificationPermission &&
                ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        if (needed) {
            vm.ui.askedNotificationPermission = true
            askNotifications.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
    }
    LaunchedEffect(notice) {
        notice?.let {
            snackbar.showSnackbar(it)
            vm.notice.value = null
        }
    }
    CompositionLocalProvider(LocalRouter provides router, LocalHaptics provides haptics) {
        // A Surface supplies the content color: plain Text outside one defaults to black, which is invisible on this dark theme.
        Surface(Modifier.fillMaxSize(), color = Pt.background, contentColor = Color.White) {
            Box(Modifier.fillMaxSize().safeDrawingPadding()) {
                val blocked = incompatible
                if (blocked != null) {
                    UpdateScreen(vm, blocked)
                } else if (hub == null || adding) {
                    PairScreen(vm)
                } else {
                    when (layout) {
                        RemoteLayout.Classic -> RemoteScreen(vm)
                        RemoteLayout.OneRemote -> OneRemoteShell(vm)
                        RemoteLayout.Adaptive -> AdaptiveShell(vm)
                        RemoteLayout.ControlCenter -> ControlCenterShell(vm)
                        RemoteLayout.AdaptiveCenter -> AdaptiveCenterShell(vm)
                    }
                    if (router.showSettings) SettingsScreen(vm) { router.showSettings = false }
                }
                SnackbarHost(snackbar, Modifier.align(Alignment.BottomCenter))
            }
        }
        if (revoked) {
            AlertDialog(
                onDismissRequest = { vm.revokedNotice.value = false },
                title = { Text("Pairing removed") },
                text = { Text("This phone was removed from the hub. Pair it again to continue.") },
                confirmButton = { TextButton({ vm.revokedNotice.value = false }) { Text("OK") } },
            )
        }
    }
}

/** E09-S04: the app and the hub speak different protocol versions, so there is no remote to show. */
@Composable
fun UpdateScreen(
    vm: AppModel,
    verdict: Compatibility,
) {
    val hub by vm.hub.collectAsState()
    val app = verdict == Compatibility.UpdateApp
    Column(Modifier.fillMaxSize().padding(24.dp).testTag("incompatible"), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(if (app) "Update the app" else "Update the hub", style = MaterialTheme.typography.headlineSmall)
        Text(
            if (app) {
                "This TV runs a newer Pi TV than this app understands. Install the current app, then try again."
            } else {
                "This app needs a newer Pi TV on the Raspberry Pi. Update Pi TV there, then try again."
            },
        )
        Button({ vm.retryCompatibility() }, Modifier.heightIn(min = 48.dp)) { Text("Try again") }
        if (hub != null) TextButton({ vm.forget() }) { Text("Forget this TV") }
    }
}

@Composable
fun PairScreen(vm: AppModel) {
    val pairing by vm.pairingId.collectAsState()
    val found by vm.found.collectAsState()
    val error by vm.error.collectAsState()
    val adding by vm.addingHub.collectAsState()
    val busy by vm.pairingBusy.collectAsState()
    var host by remember { mutableStateOf("pitv.local") }
    var code by remember { mutableStateOf("") }
    DisposableEffect(Unit) {
        vm.scan()
        onDispose { vm.stopScan() }
    }
    Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Pair with your Pi TV", style = MaterialTheme.typography.headlineSmall)
        if (pairing == null) {
            found.forEach { f ->
                OutlinedButton({ host = f.host; vm.startPairing(f.host, f.port) }, Modifier.heightIn(min = 48.dp)) { Text("${f.name} · ${f.host}") }
            }
            OutlinedTextField(host, { host = it }, label = { Text("Hub address") }, singleLine = true)
            Button({ vm.startPairing(host.trim()) }, Modifier.heightIn(min = 48.dp).testTag("connect"), enabled = !busy) {
                if (busy) {
                    CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
                    Spacer(Modifier.width(8.dp))
                    Text("Connecting…")
                } else {
                    Text("Connect")
                }
            }
        } else {
            Text("Enter the code shown on the TV")
            OutlinedTextField(code, { code = it.filter(Char::isDigit).take(8) }, label = { Text("Code") }, singleLine = true)
            Button({ vm.confirm(code) }, Modifier.heightIn(min = 48.dp), enabled = !busy) { Text(if (busy) "Pairing…" else "Pair") }
        }
        error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        if (adding) TextButton({ vm.addingHub.value = false }) { Text("Cancel") }
    }
}
