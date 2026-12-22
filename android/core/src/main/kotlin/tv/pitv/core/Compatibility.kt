package tv.pitv.core

/** Whether this app and a hub speak the same protocol, from `GET /api/v1/info` (NFR-MAINT-03, E09-S04). */
enum class Compatibility {
    Ok,

    /** The hub needs a newer app (`min_client_api` above ours). */
    UpdateApp,

    /** The hub is older than this app supports. */
    UpdateHub,
    ;

    companion object {
        const val CLIENT_API = 1
        const val MIN_HUB_API = 1

        fun check(info: HubInfo): Compatibility =
            when {
                info.minClientApi > CLIENT_API -> UpdateApp
                info.api < MIN_HUB_API -> UpdateHub
                else -> Ok
            }
    }
}
