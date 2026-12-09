package tv.pitv.app

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import tv.pitv.core.SystemStatus

/** One line for list rows: "48 °C · 1.2 of 8 GB". */
fun systemSummary(s: SystemStatus?): String {
    if (s == null) return "Restart, reboot, shut down"
    val parts = mutableListOf<String>()
    s.cpuTempC?.let { parts += "%.0f °C".format(it) }
    s.mem?.let { parts += "%.1f of %.0f GB".format(it.usedMb / 1024.0, Math.round(it.totalMb / 1024.0).toDouble()) }
    return parts.joinToString(" · ")
}

@Composable
private fun StatusRow(
    label: String,
    value: String,
) {
    Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(label)
        Text(value, color = Pt.textSecondary)
    }
}

/** Hub status from `/system/status`: version, temperature, memory, yt-dlp, throttling. */
@Composable
fun SystemStatusRows(vm: AppModel) {
    val st by vm.status2.collectAsState()
    LaunchedEffect(Unit) { vm.loadSettings() }
    val s = st
    if (s == null) {
        Text("Reading status…", color = Pt.textSecondary)
        return
    }
    StatusRow("Hub version", s.hubVersion)
    StatusRow("Uptime", "${s.uptimeS / 3600} h")
    s.cpuTempC?.let { StatusRow("CPU", "%.0f °C".format(it)) }
    s.mem?.let { StatusRow("Memory", "${it.usedMb} / ${it.totalMb} MB") }
    s.versions?.ytDlp?.let { StatusRow("yt-dlp", it) }
    s.throttled?.takeIf { it != "0x0" }?.let { Text("Power or thermal throttling: $it", color = Pt.danger) }
}

/** System status and the power buttons in a sheet (Concept C's Home tab reaches it). */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SystemSheet(
    vm: AppModel,
    onDismiss: () -> Unit,
) {
    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true), containerColor = Pt.background) {
        Column(Modifier.verticalScroll(rememberScrollState()).padding(horizontal = 20.dp).padding(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
            Text("System", style = MaterialTheme.typography.titleLarge)
            SectionLabel("Status")
            SystemStatusRows(vm)
            SectionLabel("Power")
            PowerSection(vm)
        }
    }
}
