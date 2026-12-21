# discord-identity-api (Cloudflare Workers)

[English](README.md) | [日本語](README.ja.md)

A public **API-key-free, Discord-token-free** API that returns Discord client identities, `X-Super-Properties`, and REST/Gateway headers. It is intended to be used like `api.sockets.lol` or `cordapi.dolfi.es`, without the caller needing a Discord token.

Docs page: `https://mee.bar/`  
API base: `https://mee.bar/api`

## Design

- **No API key required**: calling the API does not require authentication.
- **No Discord tokens or cookies**:
  - Responses never include `Authorization` or `Cookie`.
  - Query / JSON body fields such as `token`, `authorization`, `cookie(s)`, `access_token`, and `handoff_token` are rejected with `400`.
  - Discord-token-dependent features such as `/auth/handoff` are intentionally not exposed by this Worker.
- **Stateless**: each request generates an identity. To keep one coherent session across multiple requests, pass the returned `identity` fields (`client_launch_id`, `launch_signature`, `client_heartbeat_session_id`, `device_vendor_id`, etc.) back in the next request's query or body.
- **Profile catalog**: the 60 profiles and aliases from the Python `discord_identity` package are exported to `src/profiles.js`.
- **All major OSes**: profiles cover Windows (15), macOS (16), Linux (15), Android (9), and iOS (5) — 60 total. Platform filters accept aliases such as `mac`, `osx`, `darwin`, `win`, `iphone`, and `ipad`.

## Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/` | Landing/documentation page with per-OS profile browser |
| `GET` | `/api` | API information and endpoint list |
| `GET` | `/api/v1/health` | Health check |
| `GET` | `/api/v1/platforms` | OS summary: counts, kinds, families, profiles, and example profile IDs (`?platform=` also supported) |
| `GET` | `/api/v1/platforms/:platform` | Profiles for one OS: `windows`, `macos`, `linux`, `android`, `ios` (aliases accepted) |
| `GET` | `/api/v1/profiles` | Profile list with `facets`; filter with `?kind=web\|desktop\|mobile_app`, `?platform=macos`, `?family=chrome` (unknown values return `400 invalid_filter`) |
| `GET` | `/api/v1/profiles/:profile` | Profile details (aliases supported) |
| `GET` | `/api/v1/tls/:profile` | Per-backend TLS impersonation targets (`?profile=` also supported) |
| `GET` / `POST` | `/api/v1/properties/:profile` | `properties` / `encoded` / `headers` / `gateway_headers`, etc. (also `/api/v2/properties/:profile`) |
| `GET` / `POST` | `/api/v1/identity/:profile` | Full identity (REST headers, Gateway headers, IDENTIFY, QoS, time-spent, etc.) |
| `GET` / `POST` | `/api/v1/identity` | Select with `?profile=` or body `profile` |
| `GET` / `POST` | `/api/v1/properties` | Select with `?profile=` or body `profile` |

`profile` accepts either an ID or an alias (for example `iphone` → `discord-ios`, `desktop-stable` → `discord-desktop-stable-windows`). Legacy `/v1/*` paths redirect to `/api/v1/*` with `308`.

### Examples

```bash
# Chrome Windows identity
curl -s https://mee.bar/api/v1/identity/chrome-windows | jq

# Identities for the other OSes
curl -s https://mee.bar/api/v1/identity/chrome-macos | jq
curl -s https://mee.bar/api/v1/identity/chrome-linux | jq
curl -s https://mee.bar/api/v1/identity/chrome-android | jq
curl -s https://mee.bar/api/v1/identity/safari-ios | jq

# Platforms overview and per-OS profile list
curl -s https://mee.bar/api/v1/platforms | jq
curl -s https://mee.bar/api/v1/platforms/macos | jq .platform
curl -s 'https://mee.bar/api/v1/profiles?platform=linux&kind=desktop' | jq .profiles[].id

# Desktop properties (cordapi style)
curl -s https://mee.bar/api/v1/properties/discord-desktop-stable-windows | jq
curl -s https://mee.bar/api/v1/properties/discord-desktop-stable-macos | jq

# Aliases and filters
curl -s 'https://mee.bar/api/v1/profiles?kind=desktop&platform=windows' | jq
curl -s https://mee.bar/api/v1/identity/standard-linux | jq
curl -s https://mee.bar/api/v1/identity/android | jq
curl -s https://mee.bar/api/v1/identity/iphone | jq

# Keep the same session IDs across requests
curl -s -X POST https://mee.bar/api/v1/identity/chrome-windows \
  -H 'content-type: application/json' \
  -d '{
    "locale": "ja",
    "timezone": "Asia/Tokyo",
    "app_state": "focused",
    "launch_id": "00000000-0000-4000-8000-000000000001",
    "launch_signature": "00000000-0000-4000-8000-000000000002",
    "heartbeat_session_id": "00000000-0000-4000-8000-000000000003",
    "fingerprint": "optional-fingerprint",
    "installation_id": "optional-installation-id"
  }' | jq

# Derive a profile from an arbitrary User-Agent (Chrome 142 example)
curl -s -X POST https://mee.bar/api/v1/identity \
  -H 'content-type: application/json' \
  -d '{
    "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36",
    "xsp": {"custom_field": "value"}
  }' | jq
```

### Options

Use query parameters for `GET` and JSON body fields for `POST`.

| Field | Description |
|---|---|
| `locale` | `ja`, `en-US`, etc. |
| `timezone` | `Asia/Tokyo`, etc. |
| `app_state` | `focused` / `unfocused` / `active` / `inactive` |
| `launch_id` | `client_launch_id` (UUID) |
| `launch_signature` | UUID for web/desktop, numeric string for mobile |
| `heartbeat_session_id` | `client_heartbeat_session_id` (rotate every 30 minutes on the caller side) |
| `device_vendor_id` | Mobile `device_vendor_id` |
| `installation_id` | `X-Installation-ID` and IDENTIFY `installation_id` |
| `fingerprint` | `X-Fingerprint` |
| `initialization_timestamp` | Unix ms for OP41 `time_spent` (defaults to current time) |
| `user_agent` | Arbitrary User-Agent; if `profile` is omitted, derive the profile from the UA |
| `xsp` / `super_properties` | Override X-Super-Properties fields (JSON object or JSON string) |
| `xsp_b64` | Base64-encoded XSP JSON |
| `tls_impersonate` | Override the returned `tls_impersonate` value |

## Example response (`/api/v1/identity/chrome-windows`)

```json
{
  "profile": {
    "id": "chrome-windows",
    "kind": "web",
    "family": "chrome",
    "platform": "windows",
    "tls_impersonate": "chrome154"
  },
  "identity": {
    "locale": "en-US",
    "timezone": "UTC",
    "app_state": "unfocused",
    "client_launch_id": "...",
    "launch_signature": "...",
    "client_heartbeat_session_id": "...",
    "device_vendor_id": "",
    "installation_id": "",
    "fingerprint": ""
  },
  "properties": { "...": "X-Super-Properties object" },
  "encoded": "base64-encoded XSP",
  "headers": {
    "User-Agent": "...",
    "Sec-CH-UA": "...",
    "X-Super-Properties": "...",
    "Content-Type": "application/json"
  },
  "gateway": {
    "url": "wss://gateway.discord.gg/?v=9&encoding=json&compress=zstd-stream",
    "headers": { "...": "Gateway upgrade headers" },
    "identify": { "op": 2, "d": { "capabilities": 1767421, "properties": {}, "presence": {}, "compress": false, "client_state": {}, "qos_token": "CgIIAQ==" } },
    "qos_heartbeat": { "op": 40, "d": { "qos": { "ver": 32, "active": true, "reasons": ["foregrounded"] }, "seq": 0 } },
    "time_spent": { "op": 41, "d": {} }
  },
  "metadata": {
    "token_required": false,
    "accepts_tokens_or_cookies": false,
    "authorization_included": false,
    "cookie_included": false
  }
}
```

`headers` and `gateway.identify.d` do not include `Authorization` / `token`. Add them locally if needed.

## Arbitrary UA / XSP support

- Omit `profile` and pass only `user_agent` to derive a matching profile:
  - Chrome / Edge / Opera / Samsung Internet / Firefox / Safari / Chrome iOS / Firefox iOS
  - Discord Desktop (Electron) / Phoenix
  - Discord Android / iOS apps
  - Versions outside the catalog (such as Chrome 142) also recompute the UA version, client hints, and TLS target.
- When both `profile` and `user_agent` are provided, their kind / family / platform must match. A mismatch returns `400 USER_AGENT_MISMATCH`.
  - Brave / Vivaldi / Chromium cannot be identified from the UA alone; specify `profile` explicitly to keep the brand (Brave, etc.) while updating the version.
- `xsp` / `super_properties` / `xsp_b64` override arbitrary X-Super-Properties fields. Overrides are reflected in `properties`, `encoded`, `headers["X-Super-Properties"]`, and `gateway.identify.d.properties`.
  - If `xsp.browser_user_agent` is present and `user_agent` is omitted, it is also used for profile derivation.
  - Keys `__proto__`, `prototype`, and `constructor` are rejected.
  - Session fields such as `client_launch_id`, `launch_signature`, `client_heartbeat_session_id`, `client_app_state`, `system_locale`, and `device_vendor_id` are also synchronized into the `identity` object and headers.
- When `user_agent` is provided, the response `metadata` includes `profile_source`, `user_agent_overridden`, and `xsp_overridden`.
- Use an explicit `profile` for UA-ambiguous cases (Brave / Vivaldi / Chromium brands, Desktop release channels, iPad OS version, etc.). If an unknown UA is passed with `profile`, only the UA string is overridden; browser version and client hints remain the profile's values.

## TLS impersonation metadata

Every identity, properties, and profile-detail response includes a `tls` object with per-backend impersonation targets. You can also fetch it directly:

```bash
curl -s https://mee.bar/api/v1/tls/chrome-windows | jq .tls
```

- `profile_target`: catalog `tls_impersonate` value used by `curl_cffi`.
- `recommended_backend` / `recommended_target`: `auto` selection (`impit` where supported, otherwise `curl_cffi`).
- `backends`: `{ curl_cffi, impit, primp, rnet, wreq, tls_client }` targets or `null` when unsupported.
- `default_priority`: backend fallback order used by the Python client.
- `note`: Cloudflare Workers cannot change their own outbound TLS ClientHello. Use these targets with the local Python client `create_tls_session()`.

## Tests

```bash
npm test
```

## Limitations

- The UA parser targets browser/client formats included in the catalog. Unknown UAs can only be applied as string overrides when `profile` is provided.
- Handoff APIs that require tokens/cookies are intentionally not included. Use the local CLI / Python API with a disposable account and explicit approval.
- The API returns identity/header/property snapshots only. It does not make Discord requests or validate tokens.
- Cloudflare Workers cannot customize their outbound TLS fingerprint; the API exposes TLS impersonation targets for local clients instead.
