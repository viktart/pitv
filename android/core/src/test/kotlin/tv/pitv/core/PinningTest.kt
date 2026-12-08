package tv.pitv.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.fail
import org.junit.Test
import java.io.ByteArrayInputStream
import java.security.cert.CertificateException
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate

class PinningTest {
    private val cert = CertificateFactory.getInstance("X.509").generateCertificate(ByteArrayInputStream(TestCert.PEM.toByteArray())) as X509Certificate

    @Test fun fingerprintFormatMatchesTheHub() {
        assertEquals(TestCert.FINGERPRINT, Pinning.fingerprint(cert.encoded))
        assertEquals(
            "ba:78:16:bf:8f:01:cf:ea:41:41:40:de:5d:ae:22:23:b0:03:61:a3:96:17:7a:9c:b4:10:ff:61:f2:00:15:ad",
            Pinning.fingerprint("abc".toByteArray()),
        )
    }

    @Test fun pinnedManagerAcceptsOnlyTheMatchingLeaf() {
        Pinning.PinnedTrustManager(TestCert.FINGERPRINT.uppercase()).checkServerTrusted(arrayOf(cert), "ECDHE_ECDSA")
        try {
            Pinning.PinnedTrustManager("00:" + TestCert.FINGERPRINT.drop(3)).checkServerTrusted(arrayOf(cert), "ECDHE_ECDSA")
            fail("a wrong pin must be rejected")
        } catch (_: CertificateException) {
        }
    }

    @Test fun captureManagerRecordsTheLeaf() {
        val tm = Pinning.CaptureTrustManager()
        assertNull(tm.captured)
        tm.checkServerTrusted(arrayOf(cert), "ECDHE_ECDSA")
        assertEquals(TestCert.FINGERPRINT, tm.captured)
    }
}
