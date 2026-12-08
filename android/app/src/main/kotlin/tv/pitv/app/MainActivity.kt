package tv.pitv.app

import android.app.Application
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.compose.viewModel
import android.os.Build
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import tv.pitv.core.ConnectionState
import tv.pitv.core.HubClient
import tv.pitv.core.HubClientException
import tv.pitv.core.HubHttp
import tv.pitv.core.OkHttpTransport
import tv.pitv.core.PairConfirmRequest
import tv.pitv.core.PairStartRequest

class AppModel(app: Application) : AndroidViewModel(app) {
    private val store = SecureStore(app)
    val hub = MutableStateFlow(store.hub())
    val status = MutableStateFlow("")
    val error = MutableStateFlow<String?>(null)
    private val _pairingId = MutableStateFlow<String?>(null)
    val pairingId: StateFlow<String?> = _pairingId
    val found = MutableStateFlow<List<FoundHub>>(emptyList())
    private var client: HubClient? = null

    fun scan() = viewModelScope.launch {
        found.value = emptyList()
        runCatching {
            discoverHubs(getApplication()).collect { h -> found.value = (found.value.filter { it.id != h.id } + h) }
        }
    }

    init { hub.value?.let { h -> store.token(h.id)?.let { connect(h, it) } } }

    private fun describe(e: Throwable) = if (e is HubClientException) e.body.message else "Can't reach the TV. Is it on the same Wi-Fi?"

    fun startPairing(host: String, port: Int = 8765) = viewModelScope.launch {
        error.value = null
        runCatching {
            val http = HubHttp("http://$host:$port")
            val info = http.info()
            pendingHub = SavedHub(info.id, info.name, host, port)
            _pairingId.value = http.pairStart(PairStartRequest(Build.MODEL ?: "Android", "android")).pairingId
        }.onFailure { error.value = describe(it) }
    }

    private var pendingHub: SavedHub? = null

    fun confirm(code: String) = viewModelScope.launch {
        val h = pendingHub ?: return@launch
        val pid = _pairingId.value ?: return@launch
        runCatching {
            val r = HubHttp("http://${h.host}:${h.port}").pairConfirm(PairConfirmRequest(pid, code))
            store.saveToken(h.id, r.token); store.saveHub(h)
            hub.value = h; _pairingId.value = null
            connect(h, r.token)
        }.onFailure { error.value = describe(it) }
    }

    private fun connect(h: SavedHub, token: String) {
        client?.stop()
        client = HubClient(viewModelScope, OkHttpTransport(), "ws://${h.host}:${h.port}/api/v1/ws", token).also { c ->
            c.start()
            viewModelScope.launch {
                c.state.collect {
                    status.value = when (it) {
                        is ConnectionState.Connected -> "Connected to ${it.hello.hub.name}"
                        ConnectionState.Connecting -> "Connecting…"
                        ConnectionState.Disconnected -> "Reconnecting…"
                        ConnectionState.Unauthorized -> "Re-pair needed"
                    }
                    if (it == ConnectionState.Unauthorized) { store.forget(); hub.value = null }
                }
            }
        }
    }

    fun key(name: String) { viewModelScope.launch { runCatching { client?.send("key", buildJsonObject { put("name", name) }) }.onFailure { error.value = describe(it) } } }

    fun forget() { client?.stop(); store.forget(); hub.value = null; status.value = "" }

    override fun onCleared() { client?.stop() }
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { MaterialTheme(colorScheme = darkColorScheme()) { Root() } }
    }
}

@Composable
fun Root(vm: AppModel = viewModel()) {
    val hub by vm.hub.collectAsState()
    if (hub == null) PairScreen(vm) else RemoteScreen(vm)
}

@Composable
fun PairScreen(vm: AppModel) {
    val pairing by vm.pairingId.collectAsState()
    val found by vm.found.collectAsState()
    val error by vm.error.collectAsState()
    var host by remember { mutableStateOf("pitv.local") }
    var code by remember { mutableStateOf("") }
    Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Pair with your Pi TV", style = MaterialTheme.typography.headlineSmall)
        if (pairing == null) {
            OutlinedTextField(host, { host = it }, label = { Text("Hub address") }, singleLine = true)
            Button({ vm.startPairing(host.trim()) }, Modifier.heightIn(min = 48.dp)) { Text("Connect") }
        } else {
            Text("Enter the code shown on the TV")
            OutlinedTextField(code, { code = it.filter(Char::isDigit).take(8) }, label = { Text("Code") }, singleLine = true)
            Button({ vm.confirm(code) }, Modifier.heightIn(min = 48.dp)) { Text("Pair") }
        }
        error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
    }
}

@Composable
fun RemoteScreen(vm: AppModel) {
    val status by vm.status.collectAsState()
    val btn = Modifier.heightIn(min = 56.dp)
    Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(status, style = MaterialTheme.typography.titleMedium)
        Button({ vm.key("up") }, btn) { Text("Up") }
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Button({ vm.key("left") }, btn) { Text("Left") }
            Button({ vm.key("enter") }, btn) { Text("OK") }
            Button({ vm.key("right") }, btn) { Text("Right") }
        }
        Button({ vm.key("down") }, btn) { Text("Down") }
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Button({ vm.key("back") }, btn) { Text("Back") }
            Button({ vm.key("home") }, btn) { Text("Home") }
        }
        TextButton({ vm.forget() }) { Text("Forget this hub") }
    }
}
