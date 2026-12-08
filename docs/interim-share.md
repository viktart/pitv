# Interim share path (before the native apps exist)

Share a link from Brave (or any app) on your phone to the TV. This works over the LAN against the hub's `POST /api/v1/play` endpoint (see `api-protocol.md`).

## 1. Create a token for the shortcut

On the Pi (or `ssh pitv`):

```bash
pitvctl devices add --name "iPhone Shortcut"
```

The token is printed once; copy it. Revoke it later with `pitvctl devices revoke <id>` (list with `pitvctl devices list`). Treat it like a password. Never paste it into chats or screenshots.

The hub listens on port 8765. Use `http://pitv.local:8765` (or the Pi's IP if `.local` does not resolve on your phone).

## 2. iOS Shortcut

1. Shortcuts app → **+** → name it **Send to Pi TV**.
2. Tap the (i) button → enable **Show in Share Sheet** → accept **URLs** and **Text**.
3. Add action **Get Contents of URL**:
   - URL: `http://pitv.local:8765/api/v1/play`
   - Method: **POST**
   - Headers: `Authorization` = `Bearer <token>`
   - Request Body: **JSON**, one field: `url` (Text) = **Shortcut Input**
4. Add action **Show Notification**: "Sent to Pi TV".
5. In Brave: Share → **Send to Pi TV**. The first run asks for Local Network permission: allow it.

## 3. Android (HTTP Shortcuts app)

1. Install **HTTP Shortcuts**. Create a shortcut **Send to Pi TV**.
2. Method POST, URL `http://pitv.local:8765/api/v1/play`.
3. Header `Authorization: Bearer <token>`; header `Content-Type: application/json`.
4. Body (custom text): `{"url": "{shared_text}"}`; in the shortcut's settings enable it as a **share target** (Settings → Share) and let the shared text fill the variable `shared_text`.
5. Share from Brave → **HTTP Shortcuts** → **Send to Pi TV**.

## 4. Optional: remote buttons

Any tool that can run `pitvctl` over SSH (or KDE Connect "Run command" on the Pi) can offer buttons such as `pitvctl nav home`, `pitvctl key back` and `pitvctl playback toggle`. Note that KDE Connect remote input does not work on labwc, so use these buttons only for commands.

## 5. Troubleshooting

| Symptom | Check |
|---|---|
| 401 | Token wrong or revoked: `pitvctl devices list` |
| 422 `unsupported_url` | The shared text contained no http(s) link |
| Nothing on the TV | `tools/pi-logs.sh -f`; `pitvctl status` |
| Timeout | Phone and Pi on the same LAN? Local Network permission granted? |

Test from the Mac without a phone: `tools/wsclient.py play <url>`.
