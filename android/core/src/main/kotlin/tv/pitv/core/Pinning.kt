package tv.pitv.core

import okhttp3.OkHttpClient
import java.security.MessageDigest
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import javax.net.ssl.HostnameVerifier
import javax.net.ssl.SSLContext
import javax.net.ssl.X509TrustManager

/** Certificate pinning for the hub's self-signed certificate (E14-S02): SHA-256 of the DER leaf, colon-separated hex. */
object Pinning {
    fun fingerprint(der: ByteArray): String = MessageDigest.getInstance("SHA-256").digest(der).joinToString(":") { "%02x".format(it) }

    /** Accepts only a leaf whose fingerprint equals [pinned]. A mismatch is a hard [CertificateException]. */
    class PinnedTrustManager(private val pinned: String) : X509TrustManager {
        override fun checkClientTrusted(
            chain: Array<out X509Certificate>?,
            authType: String?,
        ) = throw CertificateException("client certificates are not used")

        override fun checkServerTrusted(
            chain: Array<out X509Certificate>?,
            authType: String?,
        ) {
            val leaf = chain?.firstOrNull() ?: throw CertificateException("no certificate presented")
            if (fingerprint(leaf.encoded) != pinned.lowercase()) throw CertificateException("hub certificate does not match the pinned fingerprint")
        }

        override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
    }

    /** Trust-on-first-use: accepts anything once and records the leaf fingerprint for the caller to compare with `/info`. */
    class CaptureTrustManager : X509TrustManager {
        @Volatile var captured: String? = null

        override fun checkClientTrusted(
            chain: Array<out X509Certificate>?,
            authType: String?,
        ) = Unit

        override fun checkServerTrusted(
            chain: Array<out X509Certificate>?,
            authType: String?,
        ) {
            captured = chain?.firstOrNull()?.let { fingerprint(it.encoded) }
        }

        override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
    }

    private fun OkHttpClient.withTrust(tm: X509TrustManager): OkHttpClient {
        val ctx = SSLContext.getInstance("TLS").apply { init(null, arrayOf(tm), null) }
        // The certificate is self-signed with CN=pitv and reached by IP or .local name, so the name is not checked; the pin is the identity.
        return newBuilder().sslSocketFactory(ctx.socketFactory, tm).hostnameVerifier(HostnameVerifier { _, _ -> true }).build()
    }

    fun pinnedClient(
        base: OkHttpClient,
        fingerprint: String?,
    ): OkHttpClient =
        if (fingerprint == null) {
            base
        } else {
            base.withTrust(
                PinnedTrustManager(fingerprint),
            )
        }

    /** Probes `https://host:port/api/v1/info` with trust-on-first-use and requires the presented certificate to equal `tls_fingerprint`. */
    suspend fun probe(
        host: String,
        port: Int,
        base: OkHttpClient = defaultOkHttp(),
    ): Pair<HubInfo, String> {
        val capture = CaptureTrustManager()
        val info = HubHttp("https://$host:$port", client = base.withTrust(capture)).info()
        val presented = capture.captured
        val reported = info.tlsFingerprint?.lowercase()
        if (presented == null || !info.tls || reported != presented) {
            throw HubClientException(ApiErrorBody("tls_mismatch", "The hub's certificate does not match what it reports. Not pairing."))
        }
        return info to presented
    }
}
