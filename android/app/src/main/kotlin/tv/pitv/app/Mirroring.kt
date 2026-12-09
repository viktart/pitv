package tv.pitv.app

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

@Composable
fun MirroringSection(vm: AppModel) {
    val mir by vm.mirroring.collectAsState()
    MirroringContent(mir, vm.mirrorStep, { vm.mirrorStep = it }) { op, port, code -> vm.mirror(op, port = port, code = code) }
}

/** Stateless so it can be tested without a ViewModel. */
@Composable
fun MirroringContent(
    mir: tv.pitv.core.MirroringState?,
    step: Int,
    setStep: (Int) -> Unit,
    mirror: (op: String, port: Int?, code: String?) -> Unit,
) {
    var port by remember { mutableStateOf("") }
    var code by remember { mutableStateOf("") }
    Text("Mirroring", style = MaterialTheme.typography.titleSmall)
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text("AirPlay receiver", Modifier.weight(1f))
        Switch(mir?.airplay?.enabled == true, { mirror(if (it) "airplay_enable" else "airplay_disable", null, null) })
    }
    Text("Apps with copy protection (Netflix and similar) show black when mirrored.", style = MaterialTheme.typography.bodySmall)
    Text("Mirror this phone (Android 11+)", style = MaterialTheme.typography.titleSmall)
    when (step) {
        0 -> {
            Text("1. Settings → About phone → tap Build number 7 times to enable Developer options.\n2. Developer options → turn on Wireless debugging.")
            Button({ setStep(1) }) { Text("Next") }
        }
        1 -> {
            Text("Wireless debugging → Pair device with pairing code. Enter the port and code it shows.")
            OutlinedTextField(port, { port = it.filter(Char::isDigit) }, label = { Text("Pairing port") }, singleLine = true)
            OutlinedTextField(code, { code = it.filter(Char::isDigit) }, label = { Text("Pairing code") }, singleLine = true)
            Button({ mirror("android_pair", port.toIntOrNull(), code); setStep(2) }) { Text("Pair") }
        }
        else -> {
            Text(if (mir?.android?.active == true) "Mirroring to the TV." else "Paired. Start mirroring (the TV connects over Wi-Fi).")
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button({ mirror("android_start", null, null) }) { Text("Start") }
                Button({ mirror("android_stop", null, null) }) { Text("Stop") }
                TextButton({ setStep(0) }) { Text("Start over") }
            }
        }
    }
}
