package tv.pitv.core

/** Throwaway self-signed ECDSA P-256 certificate (CN=pitv), generated with openssl for tests only. */
object TestCert {
    const val FINGERPRINT = "7d:ed:c9:75:2a:8a:95:f8:15:64:b6:f3:45:45:ed:4b:dc:24:c8:c0:82:4a:ee:9d:d8:20:78:e8:bc:fc:c9:ac"
    val PEM =
        """
        -----BEGIN CERTIFICATE-----
        MIIBczCCARmgAwIBAgIUflSCMJ7dFNmn4lNM7csyvoLPdJ0wCgYIKoZIzj0EAwIw
        DzENMAsGA1UEAwwEcGl0djAeFw0yNjEyMDgwMjQ5MzhaFw0zNjEyMDUwMjQ5Mzha
        MA8xDTALBgNVBAMMBHBpdHYwWTATBgcqhkjOPQIBBggqhkjOPQMBBwNCAAQe1Uub
        fAbdGvjl1fklTB6qR2yadGqWW+acE7GfLQTKPQRFcs4y5BYZycA0MeEqFbW9KRa5
        4k2yCtXESZC2T6Rco1MwUTAdBgNVHQ4EFgQUaBz8gqPW4ZOvs2wkh7KS6nFjU+Ew
        HwYDVR0jBBgwFoAUaBz8gqPW4ZOvs2wkh7KS6nFjU+EwDwYDVR0TAQH/BAUwAwEB
        /zAKBggqhkjOPQQDAgNIADBFAiEAoTnPN2jpqj5dJDgGqQ0OXvfIiweylrfDUOO+
        tkcwVD4CIDl2OAODqV9CQCLR0M+6S6hHpgONr24KC4nH7xYnBbZ1
        -----END CERTIFICATE-----
        """.trimIndent()
}
