package tv.pitv.app

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.compose.viewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import tv.pitv.core.ConnectionState
import tv.pitv.core.HubClient
import tv.pitv.core.OkHttpTransport

class RemoteViewModel : ViewModel() {
    val status = MutableStateFlow("Not paired")
    private var client: HubClient? = null

    fun connect(wsUrl: String, token: String) {
        client?.stop()
        client = HubClient(viewModelScope, OkHttpTransport(), wsUrl, token).also { c ->
            c.start()
            viewModelScope.launch { c.state.collect { status.value = if (it is ConnectionState.Connected) "Connected to ${it.hello.hub.name}" else it.toString() } }
        }
    }

    fun key(name: String) { viewModelScope.launch { runCatching { client?.send("key", buildJsonObject { put("name", name) }) } } }

    override fun onCleared() { client?.stop() }
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { MaterialTheme(colorScheme = darkColorScheme()) { RemoteScreen() } }
    }
}

@Composable
fun RemoteScreen(vm: RemoteViewModel = viewModel()) {
    val status by vm.status.collectAsState()
    Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(status, style = MaterialTheme.typography.titleMedium)
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) { Button(onClick = { vm.key("up") }) { Text("Up") } }
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Button(onClick = { vm.key("left") }) { Text("Left") }
            Button(onClick = { vm.key("enter") }) { Text("OK") }
            Button(onClick = { vm.key("right") }) { Text("Right") }
        }
        Row { Button(onClick = { vm.key("down") }) { Text("Down") } }
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Button(onClick = { vm.key("back") }) { Text("Back") }
            Button(onClick = { vm.key("home") }) { Text("Home") }
        }
    }
}
