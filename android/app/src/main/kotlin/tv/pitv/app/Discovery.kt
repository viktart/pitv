package tv.pitv.app

import android.content.Context
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.net.wifi.WifiManager
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.callbackFlow

data class FoundHub(val id: String, val name: String, val host: String, val port: Int)

/** Finds `_pitv._tcp` services (TXT: id, api, ver). Holds a multicast lock only while collected. */
fun discoverHubs(context: Context): Flow<FoundHub> = callbackFlow {
    val nsd = context.getSystemService(Context.NSD_SERVICE) as NsdManager
    val wifi = context.applicationContext.getSystemService(Context.WIFI_SERVICE) as WifiManager
    val lock = wifi.createMulticastLock("pitv-discovery").apply { setReferenceCounted(false); acquire() }

    fun report(info: NsdServiceInfo) {
        val host = info.host?.hostAddress ?: return
        val id = info.attributes["id"]?.let { String(it) } ?: info.serviceName
        trySend(FoundHub(id, info.serviceName, host, info.port))
    }

    val listener = object : NsdManager.DiscoveryListener {
        override fun onServiceFound(s: NsdServiceInfo) {
            @Suppress("DEPRECATION")
            nsd.resolveService(s, object : NsdManager.ResolveListener {
                override fun onResolveFailed(info: NsdServiceInfo, code: Int) = Unit
                override fun onServiceResolved(info: NsdServiceInfo) = report(info)
            })
        }
        override fun onServiceLost(s: NsdServiceInfo) = Unit
        override fun onDiscoveryStarted(t: String) = Unit
        override fun onDiscoveryStopped(t: String) = Unit
        override fun onStartDiscoveryFailed(t: String, code: Int) { close() }
        override fun onStopDiscoveryFailed(t: String, code: Int) = Unit
    }
    nsd.discoverServices("_pitv._tcp", NsdManager.PROTOCOL_DNS_SD, listener)
    awaitClose {
        runCatching { nsd.stopServiceDiscovery(listener) }
        if (lock.isHeld) lock.release()
    }
}
