# Discord Identity / Handoff / Public API Verification Report

- Date: 2026-12-21
- Scope: `discord-identity` (Python library + Cloudflare Workers API)
- Public API: `https://mee.bar/api`
- Tokens used: only disposable verification tokens explicitly supplied for this verification
- Note: This report contains no tokens, cookies, user IDs, or session IDs. The verification process did not store or log tokens.

---

## 1. Executive Summary

1. Discord auth tokens are strongly bound to the **source client identity** (User-Agent, client hints, `X-Super-Properties`, TLS, cookies, Gateway IDENTIFY, etc.).
2. The REST-only `/auth/handoff` → `/auth/handoff/exchange` flow was tested with a verification token obtained from Chrome 142 on Windows. The following was confirmed:
   - Chrome 142 → Chrome 142 handoff succeeded.
   - Chrome 142 → Discord Desktop (Electron stable) handoff succeeded.
   - The exchanged Desktop token reached **Gateway READY**.
   - Both Desktop and source tokens returned REST 200 at +20s and +40s.
   - A target client session appeared in `/auth/sessions`.
3. Chained handoff:
   - `Chrome 142 → Desktop → Firefox → Edge → iPhone → Android`
   - All five hops succeeded at create / exchange.
   - Each new target token returned 200 from `/users/@me`.
   - All six tokens returned REST 200 at +20s.
   - Firefox / Edge / Discord iOS / Discord Android sessions appeared in `/auth/sessions`.
4. Nine additional tokens, all obtained with the same Chrome 142 Windows UA, were tested:
   - T1 was already `401` at the start of verification; T2–T9 (eight tokens) were alive.
   - All eight accounts completed same-profile and 5-hop chained handoff.
   - All final six tokens per account (source + Desktop / Firefox / Edge / iPhone / Android) returned REST 200.
   - T2–T9 source tokens returned REST 200 and Gateway READY 8/8.
   - T2 target Gateway: Desktop / Firefox / iPhone reached READY; Edge / Android returned `op9` (INVALID_SESSION). In the follow-up after the rate limit reset, both Edge and Android reached READY with fresh direct handoffs; the earlier `op9` was not reproduced.
   - Continuous exchange requests hit `429` with `retry_after: 3595.758` seconds.
   - Follow-up after the rate limit reset: T1–T9 were all REST 200; fresh direct handoffs to Edge and Android both reached Gateway READY; +20s/+60s REST stability passed for Edge/Android targets and sources; handoff token reuse returned `429` (`retry_after` 1.451s, then 3596.615s), not `400 TOKEN_INVALID`.
5. The public API `https://mee.bar/api` is **API-key-free and Discord-token-free**, supports 60 profiles, and supports arbitrary UA / XSP overrides.
   - Python parity tests passed for all 60 profiles.
   - UA parse / round-trip tests passed for all 60 profiles.
   - Token / cookie rejection, CORS, UA derivation, and XSP overrides are tested.
6. Using a real token, API-generated Chrome 142 headers worked for `/users/@me`, `/auth/handoff`, and Desktop exchange. The 9-token verification also used API-generated headers for T2–T9 source checks and handoff creation.
7. The earlier observation that "Chrome-origin handoff tokens expire" was not reproduced in this verification. The prior failures may have been caused by UA / client hints / XSP / TLS mismatches. However, verification covered eight accounts over a limited time window and is not a universal guarantee.
8. Chrome version drift investigation: public reports warn about cross-client and UA/TLS version skew, but no direct Chrome 148 vs 149 test was found. Using the provided Chrome 142 tokens and a handoff-minted Chrome 148 token, Chrome 143/149 identities and 148 → 149 all returned REST 200 and Gateway READY; exact source/target identities stayed 200 at +10s. Version drift alone did not invalidate the tested tokens. Details in section 10.

---

## 2. Background and Problem Statement

### 2.1 Token Binding to Client Identity

Reports from December 2026, centered on `dolfies/discord.py-self#954`, describe the following behavior:

- Using a token with a client identity different from its source (Chrome / Brave / Firefox / Desktop, etc.) causes `401` or Gateway `4004` within a short time.
- The original browser / app session may also be logged out.
- Relevant fields include `Sec-CH-UA`, `X-Super-Properties`, cookies, `launch_signature`, `client_heartbeat_session_id`, `client_app_state`, `client_build_number`, and TLS fingerprint, not just the UA.

This project aims to generate a coherent identity matching the token source.

### 2.2 How Handoff Works

Discord authentication handoff is a two-step REST flow for moving an authenticated state to another client.

1. `POST /api/v9/auth/handoff`
   - Auth: source client `Authorization` required
   - Body: `{"key": "<UUID>"}`
   - Response: `{"handoff_token": "..."}`
2. `POST /api/v9/auth/handoff/exchange`
   - Auth: none (do not send `Authorization`)
   - Header: `Content-Type: application/json` required
   - Body: `{"key": "...", "handoff_token": "..."}`
   - Response: `{"token": "...", "user": {...}}`

Handoff tokens are single-use and can only be exchanged from the same IP that created them (Discord Userdoccers).

---

## 3. Implementation Overview

### 3.1 Python Library (`discord_identity/`)

- Catalog of 60 profiles (web / desktop / mobile app)
- `Identity` coherently generates REST headers, XSP, Gateway upgrade headers, IDENTIFY, OP40/OP41, and science payloads.
- `handoff.py` implements REST-only `/auth/handoff` / `/auth/handoff/exchange`:
  - Create with the source identity.
  - Exchange with the target identity.
  - Merge exchange response `Set-Cookie` into target `Identity.cookies`.
  - Redact tokens / handoff tokens in repr and CLI output.
  - Retry 429 / 5xx using `retry_after`.
  - Fall back to urllib when no TLS backend is available under `auto`.
- `transport.py` provides `create_tls_session()` / `create_http_session()` with `curl_cffi`, `impit`, `primp`, `rnet`, `wreq`, and `tls_client`; `auto` prefers `impit` where supported and falls back to `curl_cffi`. Integrated into handoff, identity seeding, `/apex/experiments`, `/science` submit, `/app` bootstrap, and CLI `--tls-backend`.
- `get_profile()` overrides for web / desktop / mobile UA and version now recompute client hints, `tls_impersonate`, `client_version`, etc. (previously stale profile values remained — a latent bug).
- CLI: `handoff create|exchange|flow` (live execution requires `--confirm-live`).

### 3.2 Public API (`worker/`, `https://mee.bar/api`)

- No API key, no Discord token.
- Response fields:
  - `properties`: X-Super-Properties object
  - `encoded`: base64 XSP
  - `headers`: REST headers (no `Authorization` / `Cookie`)
  - `gateway`: URL, upgrade headers, IDENTIFY without token, OP40/OP41
  - `profile`: effective profile description
  - `metadata`: token-free / override state
- Main endpoints:
  - `GET /` — landing/docs page
  - `GET /api` — API information and endpoint list
  - `GET /api/v1/health`
  - `GET /api/v1/platforms` / `GET /api/v1/platforms/:platform`
  - `GET /api/v1/profiles` (`facets`; `?kind=`, `?platform=`, `?family=`, platform aliases, `400 invalid_filter` on unknown filters)
  - `GET /api/v1/profiles/:profile`
  - `GET|POST /api/v1/properties/:profile` (also `/api/v2/properties/:profile`)
  - `GET|POST /api/v1/identity/:profile`
  - `GET|POST /api/v1/identity` (`?profile=` / body `profile`)
- Arbitrary UA / XSP support:
  - Passing `user_agent` derives a profile from the UA and recomputes version, client hints, and `tls_impersonate`.
  - Supported UAs: Chrome / Edge / Opera / Samsung Internet / Firefox / Safari / Chrome iOS / Firefox iOS / Discord Desktop (Electron) / Phoenix / Discord Android / iOS apps.
  - `xsp` / `super_properties` / `xsp_b64` override arbitrary XSP fields.
  - Overrides are reflected in `properties`, `encoded`, headers, and IDENTIFY.
  - `xsp.browser_user_agent` is also used for UA derivation when `user_agent` is omitted.
- Token / cookie handling:
  - Responses never include `Authorization` / `Cookie`.
  - Query / body fields such as `token`, `authorization`, `cookie(s)`, `access_token`, and `handoff_token` are rejected with `400`.
  - `/auth/handoff` is not exposed by the public Worker.

---

## 4. Verification Methods and Results

### 4.1 Automated Tests

| Target | Command | Result |
|---|---|---|
| Python | `python3 -m compileall -q .` + `python3 -m unittest discover -s tests -v` | **70 tests passed** |
| Worker | `cd worker && npm test` | **89 tests passed** |

Breakdown of the 89 Worker tests:

- Python parity for all 60 profiles (XSP, encoded, REST headers, Gateway headers, IDENTIFY, OP40/OP41, describe)
- UA parse / `applyUserAgentToProfile` round-trip for all 60 profiles
- `profileFromUserAgent` derivation for unambiguous stable profiles
- Chrome 142 client hints / TLS target verification
- API tests (profiles, identity, properties, CORS, errors, token/cookie rejection, arbitrary UA, XSP overrides, XSP session field sync, XSP validation)
- Platform/OS tests (`/api/v1/platforms`, `/api/v1/platforms/:platform`, aliases, filter validation, facets, OS-specific examples, per-OS identity/properties/tls coverage, landing-page OS tabs)
- QoS heartbeat string version conversion and `gatewayUrl(null)` null safety

### 4.2 Unauthenticated API Contract Probes

Probed Discord's unauthenticated endpoints without a token.

| Request | Result |
|---|---|
| `POST /api/v9/auth/handoff/exchange` with invalid `handoff_token` | `400` / code `50035` / `handoff_token: TOKEN_INVALID` |
| Missing `key` | `400` / `BASE_TYPE_REQUIRED` |
| Missing `handoff_token` | `400` / `BASE_TYPE_REQUIRED` |
| Missing `Content-Type: application/json` | `400` / `CONTENT_TYPE_INVALID` |
| Invalid `Authorization` on exchange | Body validation proceeds; `Authorization` is ignored |
| Create unauthenticated or with invalid `Authorization` | `401` / code `0` |
| Create with cookies only | `401` / code `0` |
| Exchange response | Sets `__dcfduid` / `__sdcfduid` (and sometimes `_cfuvid`) `Set-Cookie` even on errors |

`/login/handoff?handoff_token=...&handoff_key=...` returns SPA HTML. The exchange call site was not found in the loaded public JS chunks (only endpoint definitions in `web.js`).

### 4.3 Real-Token Handoff Verification (Chrome 142 Windows)

Identity used:

- UA: `Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36`
- `Sec-CH-UA`: `"Chromium";v="142", "Google Chrome";v="142", "Not_A Brand";v="99"`
- `tls_impersonate`: `chrome142`
- XSP: `browser_version=142.0.0.0`, `client_build_number=698700`, locale `en-US`, timezone from runtime environment (Asia/Dubai)

| Step | Result |
|---|---|
| Source `/users/@me` | `200` |
| Chrome 142 → Chrome 142: `/auth/handoff` create | Success (handoff_token 61 chars) |
| Chrome 142 → Chrome 142: exchange | Success (new token 72 chars) |
| Exchanged token `/users/@me` | `200` |
| Source token `/users/@me` | `200` |
| Chrome 142 → Desktop (`discord-desktop-stable-windows`): create | Success |
| Chrome 142 → Desktop: exchange | Success |
| Desktop token `/users/@me` | `200` |
| Desktop token Gateway | HELLO op10 (heartbeat 41250) → IDENTIFY → **READY** (user / analytics_token / session fields present) |
| At +20s / +40s | Desktop token `200`, source token `200` |
| `/auth/sessions` | `Discord Client` session added |

### 4.4 Chained Handoff Verification

Executed `Chrome 142 → Desktop → Firefox → Edge → iPhone → Android`, using each hop's new token as the next source token.

| Hop | Create | Exchange | New token `/users/@me` | Notes |
|---|---|---|---|---|
| Chrome 142 → Desktop | Success | Success | `200` | `discord-desktop-stable-windows` |
| Desktop → Firefox | Success | Success | `200` | `firefox-windows` |
| Firefox → Edge | Success | Success | `200` | `edge-windows` |
| Edge → iPhone | Success | Success | `200` | `discord-ios` |
| iPhone → Android | Success | Success | `200` | `discord-android` |

Additional checks:

- All six tokens (Chrome 142 / Desktop / Firefox / Edge / iPhone / Android) returned `200` from `/users/@me` at chain completion and **+20s**.
- `/auth/sessions` showed:
  - Windows `Discord Client`
  - Windows `Firefox`
  - Windows `Edge`
  - `Discord iOS`
  - `Discord Android`
  - Existing Chrome sessions remained.
- In the single-token test, Gateway READY was verified only for the Desktop hop. See section 4.5 for the 9-token Gateway results.

### 4.5 Nine-Token Additional Verification (Chrome 142 UA)

Nine additional tokens (T1–T9, all obtained with the same Chrome 142 Windows UA) were tested.

#### 4.5.1 Source Token Health

| Token | Source `/users/@me` | Notes |
|---|---|---|
| T1 | `401` | Already invalid at start; excluded from further tests |
| T2 | `200` | Chained handoff performed |
| T3 | `200` | Same |
| T4 | `200` | Same |
| T5 | `200` | Same |
| T6 | `200` | Same |
| T7 | `200` | Same |
| T8 | `200` | Same |
| T9 | `200` | Same |

- T2–T9 were eight distinct accounts (user IDs not disclosed).
- Source checks used headers generated by `https://mee.bar/api/v1/identity` from the Chrome 142 `user_agent`.

#### 4.5.2 Chained Handoff Across Eight Accounts

For each of T2–T9, ran `Chrome 142 → Desktop → Firefox → Edge → iPhone → Android`.

| Token | Source | Chrome→Desktop | Desktop→Firefox | Firefox→Edge | Edge→iPhone | iPhone→Android | Final 6 tokens REST |
|---|---|---|---|---|---|---|---|
| T2 | 200 | 200 | 200 | 200 | 200 | 200 | All 200 |
| T3 | 200 | 200 | 200 | 200 | 200 | 200 | All 200 |
| T4 | 200 | 200 | 200 | 200 | 200 | 200 | All 200 |
| T5 | 200 | 200 | 200 | 200 | 200 | 200 | All 200 |
| T6 | 200 | 200 | 200 | 200 | 200 | 200 | All 200 |
| T7 | 200 | 200 | 200 | 200 | 200 | 200 | All 200 |
| T8 | 200 | 200 | 200 | 200 | 200 | 200 | All 200 |
| T9 | 200 | 200 | 200 | 200 | 200 | 200 | All 200 |

- Each cell is the `/users/@me` result using the new token after exchange.
- All 40 hops across eight accounts succeeded at create / exchange, and each new token returned `200`.
- Each account's final six tokens (source + five targets) returned `200` immediately after verification.
- T2 also succeeded at same-profile `Chrome 142 → Chrome 142` (target REST 200).

#### 4.5.3 Gateway READY

- **Source tokens T2–T9**: Gateway READY 8/8 (HELLO op10 → IDENTIFY → READY with user / analytics_token / session_id).
- **T2 chain targets** (REST `/users/@me` was 200 for all targets immediately before Gateway):

| Target | Gateway READY | Notes |
|---|---|---|
| Desktop | Success | READY received |
| Firefox | Success | READY received |
| Edge | Failed | `op9` (INVALID_SESSION, `d: false`) |
| iPhone | Success | READY received |
| Android | Failed | `op9` (INVALID_SESSION, `d: false`) |

- Edge / Android returned REST `200` immediately before the Gateway test but Gateway returned `op9`. In the follow-up after the rate limit reset, fresh direct handoffs to `edge-windows` and `discord-android` both reached Gateway READY; the earlier `op9` was not reproduced. The cause of the earlier failure remains unidentified.

#### 4.5.4 Error Cases

- **Wrong key**: `400` / code `50035` / `Invalid Form Body`.
- **Correct key after wrong key**: Exchange succeeded (target REST 200). A wrong key does not consume the handoff token.
- **Handoff token reuse**: First exchange succeeded and target REST was 200. The second exchange returned `429` with `retry_after: 1.451` seconds; after waiting and retrying, it returned `429` with `retry_after: 3596.615` seconds. `400 TOKEN_INVALID` was not observed; reuse triggered rate limiting.
- **Source token after error tests**: `200`.

#### 4.5.5 Rate Limit

- Near the end of the 9-token verification, `/auth/handoff/exchange` returned `429` with `retry_after: 3595.758` seconds (about one hour).
- Tools performing many handoffs quickly must account for this rate limit, serialize requests, wait, and resume.
- After hitting the limit, handoff creation was stopped; only read-only REST / Gateway checks on existing source tokens continued.

#### 4.5.6 Additional Stability Checks

- T2–T9 source tokens remained REST 200 after chained verification and additional Gateway checks.
- T2–T9 source tokens reached Gateway READY 8/8.
- Full +20s / +60s stability for all chained target tokens was not collected due to the rate limit and the verification script's session lifetime. The single-token test confirmed Desktop / source at +40s and all six chain tokens at +20s.

#### 4.5.7 Follow-up Verification After Rate Limit Reset

The verification was rerun after the rate limit reset using the same Chrome 142 Windows UA tokens. Tokens were read only in memory and were not printed or stored.

- **Unauthenticated exchange**: invalid handoff token returned `400` / code `50035` / `TOKEN_INVALID`, confirming the endpoint was no longer rate-limited for normal requests.
- **Source tokens**: T1–T9 all returned `/users/@me` `200` (T1 had returned `401` during the earlier run).
- **Edge target** (`edge-windows`): fresh `Chrome 142 → Edge` handoff create/exchange succeeded; target REST `200`; Gateway READY (HELLO op10 → IDENTIFY → READY with user / analytics_token / session_id).
- **Android target** (`discord-android`): fresh `Chrome 142 → Android` handoff create/exchange succeeded; target REST `200`; Gateway READY. The READY frame was a compressed binary frame and was decoded successfully with zstd.
- **Stability**: Edge and Android target tokens and their source tokens returned REST `200` at +20s and +60s.
- **Reuse behavior**: first exchange succeeded; immediate second exchange returned `429` with `retry_after: 1.451` seconds; retrying after waiting returned `429` with `retry_after: 3596.615` seconds. `400 TOKEN_INVALID` was not observed for reuse.
- **Post-test source state**: T1–T9 all returned `/users/@me` `200`.

### 4.6 Public API Real-Token Verification

Applied Chrome 142 headers generated by `https://mee.bar/api` to a real token.

| Check | Result |
|---|---|
| `POST /api/v1/identity` with Chrome 142 `user_agent` | `200`, profile `chrome-windows`, `browser_version=142.0.0.0`, `tls_impersonate=chrome142`, `Sec-CH-UA` 142, `profile_source=user_agent` |
| Response `Authorization` / `Cookie` | Not included |
| `gateway.identify.d.token` | Not included |
| `POST /api/v1/identity/chrome-windows` with `xsp` override | `200`, reflected in `properties` / `encoded` / IDENTIFY, `xsp_overridden=true` |
| API headers + real token `/users/@me` | `200` |
| API headers + real token `/auth/handoff` create | `200` |
| Exchange with Desktop identity | Success |
| Desktop token `/users/@me` | `200` |
| Source token `/users/@me` after verification | `200` |

### 4.7 Public API Token / Cookie Rejection

Verified on `https://mee.bar/api`:

- `?token=...` / `?authorization=...` / `?cookies=...` / `?access_token=...` → `400` / `tokens_not_accepted`
- POST body `handoff_token`, etc. → `400` / `tokens_not_accepted`
- Error responses do not echo submitted values
- Sending an `Authorization` header to the API does not forward it in the response
- CORS preflight → `204`

### 4.8 Operational Observation (Cloudflare Edge)

During verification, requests to `https://mee.bar/api` using the **default Python urllib User-Agent** (`Python-urllib/3.14`) returned `403` (`error code: 1010`) from Cloudflare edge.

- `curl`, Python `requests`, and custom User-Agents returned `200`.
- Some `curl_cffi` TLS impersonation targets saw connection resets (retries succeeded).
- This is caused by Cloudflare zone bot / browser integrity checks, not the Worker. If the public API is to be widely used from Python clients, zone settings should be reviewed.

### 4.9 Live Arbitrary UA / XSP API Verification

Ran **981 live API checks** against `https://mee.bar/api` for arbitrary UA / XSP support, with **0 failures**.

| Check | Result |
|---|---|
| All 60 profiles with `profile` + `user_agent` | 60/60 success; verified profile / UA / XSP / encoded / headers / IDENTIFY consistency and absence of `Authorization` / `Cookie` / `token` |
| Unambiguous stable profiles with `user_agent` only | 27/27 success (profile derivation, `metadata.profile_source=user_agent`) |
| 10 custom UA cases | 10/10 success (Chrome 142 / Chrome 143 macOS / Edge 142 / Firefox 161 / Safari 27 / Chrome Android 145 / Desktop custom / Phoenix custom / Android custom / iOS custom) |
| XSP overrides | Verified arbitrary fields, `browser_version`, session fields (launch ID / signature / heartbeat / app_state / locale / device_vendor_id) sync, `xsp_b64`, headers / IDENTIFY / OP41 reflection |
| Rejection / errors | `token` / `cookie(s)` query/body rejected with 400 (values not echoed), unknown UA 400, profile mismatch 400 |

### 4.10 Latent Bug Fixes

| Area | Fix |
|---|---|
| Python `get_profile()` | Recompute client hints and `tls_impersonate` when web profile `browser_version` / `browser_major` / `user_agent` overrides are used. Also update `client_version` / `client_build_number` / hints / TLS for desktop / mobile UA overrides. |
| Worker `Identity` | When `xsp` overrides `client_launch_id` / `launch_signature` / `client_heartbeat_session_id` / `client_app_state` / `system_locale` / `device_vendor_id`, sync them into the `identity` object, headers, and OP41. |
| Worker validation | Reject non-string `xsp.browser_user_agent` with 400. Measure POST body size in bytes. |
| Worker `Identity` | Convert string QoS heartbeat `version` to a number. Null-safe `gatewayUrl(null)`. Fall back to default on invalid `heartbeat_ttl`. |
| Worker docs | Split `worker/README.md` (English) and `worker/README.ja.md` (Japanese). |

---

## 5. Discussion

### 5.1 Why Handoff Succeeded

In this verification, the source client's UA / client hints / XSP / TLS target matched, and the target client also used a coherent identity for exchange. Earlier failures may have been caused by identity mismatches, such as using Chrome 160 UA / hints for a Chrome 142 token.

### 5.2 Target Session Handling

The appearance of Firefox / Edge / Discord iOS / Discord Android sessions in `/auth/sessions` suggests that the exchanged token is treated as a new session usable with the target client identity. The source token did not expire within the verification scope.

### 5.3 API Arbitrary UA / XSP Support

- The UA parser handles all 60 catalog profile UAs, and `applyUserAgentToProfile` round-trips each profile exactly.
- Versions outside the catalog (such as Chrome 142) recompute version / hints / TLS target from the UA.
- Arbitrary XSP field overrides are consistently reflected in `encoded` / headers / IDENTIFY.
- Brave / Vivaldi / Chromium cannot be distinguished from the UA alone; an explicit `profile` is required.
- Desktop release channels, iPad OS version, and similar UA-invisible data require an explicit `profile`.
- Live API verification executed 981 checks (60 explicit profiles, 27 derived, 10 custom UAs, XSP overrides, rejection/errors) with 0 failures.
- Python `get_profile()` now recomputes hints / TLS for web / desktop / mobile UA and version overrides, but full UA-to-profile derivation is only in the Worker API.

### 5.4 Security and Operations

- The public API never accepts tokens or cookies.
- Handoff remains limited to the local CLI / Python API and is not exposed by the public Worker.
- Cloudflare edge bot checks return 403 for some clients; guidance to use `requests` / `curl` / custom User-Agents is needed for API users.
- Verification requires disposable accounts and explicit approval. Discord ToS / account suspension risk remains.

---

## 6. Limitations and Unverified Items

1. **Account count**: 9 tokens, all obtained with Chrome 142 Windows UA. T1 was `401` in the first run and `200` in the follow-up; T1–T9 were all live in the follow-up.
2. **Time range**: single token up to +40s (Desktop); 9-token verification checked REST immediately after chains and source token REST / Gateway afterwards. The follow-up confirmed +20s / +60s REST stability for Edge/Android targets and sources; the full 48-token matrix was not collected.
3. **Gateway**: T2–T9 source tokens were 8/8 READY. Target Gateway was tested only on T2 in the chain run: Desktop / Firefox / iPhone READY; Edge / Android `op9` (INVALID_SESSION). Follow-up fresh direct handoffs to Edge and Android both reached READY; the earlier `op9` was not reproduced, and its cause remains unresolved.
4. **Other clients**: real tokens were Chrome 142 only. No real-token verification for other browsers / versions / Desktop channels / Phoenix.
5. **Error cases**: wrong key returns 400 and the correct key can still exchange. Handoff token reuse returned `429` (`retry_after` 1.451s, then 3596.615s) rather than `400 TOKEN_INVALID`. IP mismatch and expiry remain untested.
6. **Rate limit**: `/auth/handoff/exchange` returned `429` with `retry_after: 3595.758` seconds. Large verification runs must be split over time.
7. **API UA parser**: covers catalog formats. Unknown UAs can only be string-overridden with `profile`. Brave / Vivaldi / Chromium require explicit profile.
8. **Python UA support**: `get_profile()` recomputes hints / TLS for overrides, but profile derivation from UA exists only in the Worker API.
9. **Public API edge settings**: Python urllib default UA returns Cloudflare 403 (`error code: 1010`).

---

## 7. Remaining Work and Retest Plan

### 7.1 High Priority

1. **Explain the earlier Edge / Android Gateway `op9`**
   - Follow-up fresh direct handoffs to Edge and Android both reached Gateway READY; the earlier `op9` was not reproduced.
   - The cause remains unidentified; monitor for recurrence and capture raw frames if it happens again.
2. **Clarify handoff token reuse semantics**
   - Follow-up reuse attempts returned `429` (`retry_after` 1.451s, then 3596.615s), not `400 / TOKEN_INVALID`.
   - Determine whether `400 TOKEN_INVALID` occurs for reuse under different timing or after the long rate limit resets.
3. **+20s / +60s stability for the full chained matrix**
   - Follow-up confirmed +20s / +60s REST stability for Edge/Android targets and sources; the full 48-token matrix (source + five targets across eight accounts) remains to be collected.

### 7.2 Medium Priority

4. **Other UA / version verification**
   - Real tokens for Chrome versions other than 142, Edge, Firefox, Safari, Desktop channels, Phoenix, Android / iOS.
   - Real browser-login tokens from adjacent Chrome versions (e.g. Chrome 148 → 149) and longer-term stability beyond +10s.
   - Verify headers generated by `mee.bar/api` `user_agent` / `xsp` modes with real tokens.
5. **Error cases**
   - IP mismatch (proxy), expired handoff token, invalid key format, invalid Content-Type.
6. **Other Gateway hops**
   - Gateway READY for Firefox / Edge / iPhone / Android across multiple accounts.
7. **Exact rate-limit scope**
   - Per-account vs per-IP, `/auth/handoff` vs `/auth/handoff/exchange`, exact reset conditions.

---

## 8. API Usage Examples

```bash
# List profiles
curl -s https://mee.bar/api/v1/profiles | jq

# Chrome Windows identity
curl -s https://mee.bar/api/v1/identity/chrome-windows | jq

# Derive profile from an arbitrary UA (Chrome 142)
curl -s -X POST https://mee.bar/api/v1/identity \
  -H 'content-type: application/json' \
  -d '{
    "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
  }' | jq

# XSP override
curl -s -X POST https://mee.bar/api/v1/identity/chrome-windows \
  -H 'content-type: application/json' \
  -d '{"xsp": {"custom_field": "value"}}' | jq

# Keep session IDs consistent
curl -s -X POST https://mee.bar/api/v1/identity/chrome-windows \
  -H 'content-type: application/json' \
  -d '{
    "locale": "ja",
    "timezone": "Asia/Tokyo",
    "app_state": "focused",
    "launch_id": "00000000-0000-4000-8000-000000000001",
    "launch_signature": "00000000-0000-4000-8000-000000000002",
    "heartbeat_session_id": "00000000-0000-4000-8000-000000000003"
  }' | jq
```

Returned `headers` and `gateway.identify` do not include `Authorization` / `token`. Add them locally if needed.

---

## 9. Security / Ethics

- No tokens, cookies, user IDs, or session IDs are stored in this report or repository.
- Verification was performed only with tokens explicitly supplied for this verification.
- The public API does not accept Discord tokens or cookies.
- Handoff is limited to the local CLI / Python API and is not implemented in the public Worker.
- Selfbots, automation, and token transfer carry account-suspension risk under Discord ToS. Use disposable accounts for verification.

---

## 10. Chrome Version Drift: Chrome 148 → 149 Investigation

### 10.1 Research question

What happens when a token minted by one Chrome version is used with a slightly different Chrome version — for example, a token obtained from Chrome 148 presented with a Chrome 149 identity?

### 10.2 Public information reviewed

- **[dolfies/discord.py-self#954](https://github.com/dolfies/discord.py-self/issues/954)** (opened 2026-12-19, updated 2026-12-21): documents token invalidation when client identity does not match the source client. Examples include Brave 159 token used with Chrome 160 identity, Desktop token used with Chrome web identity, and Firefox token presented as Chrome. The report recommends matching UA, `Sec-CH-UA`, XSP, cookies, Gateway IDENTIFY, and TLS.
  - Comment by **aamiaa** (2026-12-19) reports **API-only** tests: changing XSP `browser` invalidated the token; changing XSP `os` and the IP address together invalidated it; changing User-Agent, `Sec-CH-UA`, `dcfduid` cookies, launch signature, session ID, build number, **browser version**, etc. did **not** invalidate it, even when the IP changed in the same step.
- **[Demonic1594/better.py-self#39](https://github.com/Demonic1594/better.py-self/issues/39)** (2026-11-26): observed a live session terminated about 3 seconds after READY while presenting a Chrome 159 UA over a `chrome152` TLS fingerprint. Pinning the advertised version to the TLS ceiling kept the same account connected for hours. The author explicitly calls this correlation, not proven causation, but highlights UA/XSP/TLS version consistency.
- **[otnc/discord-join-requests#8](https://github.com/otnc/discord-join-requests/issues/8)** (2026-12-18): describes token invalidation after running a stale Chrome 131/build 349522 identity alongside a desktop identity; another report in the thread describes a Firefox token used with a Chrome 160 identity being killed within seconds. The thread recommends runtime build/version refresh and one identity for REST and Gateway.
- No public report was found that directly tests **Chrome 148 vs Chrome 149**. Searches for the exact versions did not produce a direct test result.
- Overall, public evidence consistently warns about cross-client and UA/TLS version skew, while direct evidence for adjacent Chrome major versions is sparse and API-only.

### 10.3 Verification with the provided tokens

- **Tokens:** T1–T9 from the earlier Chrome 142 Windows UA set (section 4.5). All 9 were REST 200 at the start of this verification. Tokens were read in memory only and were not printed or stored.
- **Backend:** `curl_cffi` using the profile's `tls_impersonate`. In the catalog, Chrome 142/143 map to `chrome142`, and Chrome 148/149 map to `chrome146`. The 148↔149 test therefore uses the same TLS target and isolates UA / client hints / XSP version fields.
- **Checks:** REST `GET /api/v9/users/@me`, Gateway HELLO op10 → IDENTIFY → READY, exact Chrome 142 REST after mismatch, and a +10s recheck. For 148→149, a fresh handoff token was created from T3 (Chrome 142 source) to a Chrome 148 target, then the resulting token was used with Chrome 149 identity.

| Test | Token | Identity used | REST | Gateway | Exact identity after | +10s |
|---|---|---|---|---|---|---|
| T1 | Chrome 142 token | Chrome 143 | `200` | READY | `200` (Chrome 142) | `200` |
| T2 | Chrome 142 token | Chrome 149 | `200` | READY | `200` (Chrome 142) | `200` |
| T3 | Handoff-minted Chrome 148 token | Chrome 148, then Chrome 149 | `200` / `200` | READY / READY | `200` (Chrome 148) | `200` (148 and 149) |
| T4 | Chrome 142 token | XSP `browser_version` only changed to 149 | `200` | READY | `200` (Chrome 142) | `200` |
| T5 | Chrome 142 token | UA/client hints 149, XSP `browser_version` 142 | `200` | READY | `200` (Chrome 142) | `200` |

- Post-test state: T1–T9 all returned REST `200`; T1, T2, and T3 source tokens returned Gateway READY with exact Chrome 142 identity.
- T3 source token remained REST `200` after the Chrome 142 → Chrome 148 → Chrome 149 test.

### 10.4 Result

- Using a handoff-minted **Chrome 148 token with a coherent Chrome 149 identity** did **not** invalidate the token: REST `200`, Gateway READY, exact Chrome 148 identity still `200` after the mismatch and at +10s, and the source Chrome 142 token remained `200`.
- Chrome 142 tokens also survived Chrome 143 and Chrome 149 identities (REST `200` + Gateway READY), as well as partial version mismatches (XSP version only; UA/hints version only) without invalidation.
- This matches aamiaa's API-only observation that browser version alone did not invalidate the token, and extends the observation to Gateway READY and a handoff-minted Chrome 148 → Chrome 149 case in this environment.
- It does **not** prove version drift is always safe:
  - The "Chrome 148 token" was minted through handoff, not by an actual Chrome 148 browser login.
  - One token/account was used per scenario and checks were short (+10s).
  - Chrome 148 and 149 used the same `chrome146` TLS target, not an exact Chrome 149 TLS profile.
  - Public reports show cross-client mismatch and UA/TLS version skew can correlate with invalidation.
  - Conservative guidance remains: match the exact version and TLS target where possible, and especially avoid cross-browser/cross-OS or large UA/TLS version skew.

### 10.5 Answer to the Chrome 148 → 149 question

In this verification, a Chrome 148 token presented with a Chrome 149 identity **continued to work**: REST `200`, Gateway READY, exact Chrome 148 identity still `200`, and the source session remained alive. No immediate token invalidation was observed from the 148 → 149 version change alone.

If "login" means a token actually issued by a real Chrome 148 browser session, that exact scenario was not available; the test used a handoff-minted Chrome 148 token. Treat the result as evidence that a one-major Chrome version drift alone is tolerated in the tested path, not as a universal guarantee.

### 10.6 Re-verification with `impit` TLS impersonation

The same matrix was re-run on 2026-12-21 15:14–15:15 (+0400) with the `impit` TLS backend (`create_tls_session(..., backend="impit")` and `handoff_identity(..., backend="impit")`).

- **TLS fingerprint:** `impit` for Chrome 142 produced JA4 `t13d1516h2_8daaf6152771_d8a2da3f94cd` over HTTP/2, identical to `curl_cffi` with `chrome142`.
- **Target mapping:** Chrome 142/143 profiles map to `chrome142`. Chrome 148/149 profiles have catalog `tls_impersonate="chrome146"`; `impit` has no `chrome146` identifier, so the nearest available target is `chrome142` (available versions near it are 142 and 151). Under `impit`, the Chrome 148/149 tests therefore used a larger TLS version gap than `curl_cffi` (`chrome146`).
- **Transport scope:** REST and handoff used `impit`. Gateway IDENTIFY used a WebSocket client, so the upgrade did not use `impit`'s TLS stack.

| Test | Token | Identity used | TLS target | REST | Gateway | Exact identity after | +10s |
|---|---|---|---|---|---|---|---|
| T1 | Chrome 142 token | Chrome 143 | `chrome142` | `200` | READY | `200` (Chrome 142) + READY | `200` |
| T2 | Chrome 142 token | Chrome 149 | `chrome142` | `200` | READY | `200` (Chrome 142) + READY | `200` |
| T3 | Handoff-minted Chrome 148 token | Chrome 148, then Chrome 149 | `chrome142` | `200` / `200` | READY / READY | `200` (Chrome 148) | `200` (148 and 149) |
| T4 | Chrome 142 token | XSP `browser_version` only changed to 149 | `chrome142` | `200` | READY | `200` (Chrome 142) + READY | `200` |
| T5 | Chrome 142 token | UA/client hints 149, XSP `browser_version` 142 | `chrome142` | `200` | READY | `200` (Chrome 142) + READY | `200` |

- T3 handoff (Chrome 142 → Chrome 148) succeeded with `impit`; the source T3 token remained REST `200`.
- Post-test state: T1–T9 all returned REST `200` with exact Chrome 142 identity.
- **Transient `op9`:** the exact Chrome 148 re-IDENTIFY after the Chrome 149 connection returned Gateway `op9` once (REST `200`). A replicate sequence on T7 (142 → 149 → 142) also returned `op9` on the final exact IDENTIFY, while T8 with the same sequence returned READY; T7's exact Chrome 142 retry 5 seconds later returned READY and REST `200`. This is consistent with transient Gateway IDENTIFY/session churn during rapid repeated connections rather than token invalidation.
- **Result:** using `impit` TLS impersonation did not change the outcome. A handoff-minted Chrome 148 token presented with a Chrome 149 identity still returned REST `200` and Gateway READY, exact identities stayed `200` at +10s, and all T1–T9 source tokens remained alive.

---

## 11. Token Invalidation Conditions: Minimal Checker vs XSP Browser Mismatch (2026-12-23)

### 11.1 Research question

A token obtained with a Chrome 159 macOS identity (`User-Agent` Chrome/159.0.0.0 macOS; `Sec-CH-UA` `"Google Chrome";v="159", "Not/A)Brand";v="8", "Chromium";v="159"`) was checked with a minimal Chrome 131 Windows token checker (`Authorization`, `Accept`, `Accept-Language`, `User-Agent`, `X-Discord-Locale`, `X-Debug-Options`, `Content-Type`; no `X-Super-Properties`, cookies, fingerprint, client hints, or fetch metadata). The checker returned `200` and the token did not become invalid. Why?

### 11.2 Method

- **Source token:** user-supplied Chrome 159 macOS token. The source token was only used with its matching Chrome 159 macOS identity for health checks and handoff creation; it was never used for destructive probes.
- **Sacrificial tokens:** handoff-minted Chrome 159 macOS tokens (`Chrome 159 macOS → Chrome 159 macOS`), created from the source token. Each destructive probe used a fresh handoff token; the source token remained REST `200` throughout.
- **Health checks:** `GET /api/v9/users/@me` with the exact Chrome 159 macOS identity (UA, `Sec-CH-UA`, XSP, TLS `chrome154`) at +0s, +5s, and +20s after each probe.
- **REST probes:** `GET /api/v9/users/@me` with the source headers and one field changed, or with the minimal checker headers plus a custom XSP.
- **Gateway probes:** WebSocket `wss://gateway.discord.gg/?v=9&encoding=json`, HELLO op10 → IDENTIFY op2 → READY/close, with the source upgrade headers and a modified IDENTIFY `properties`.
- **IP-change probes:** the same Chrome 159 macOS identity and TLS `chrome154` sent through a Tokyo SOCKS5 proxy (egress `37.19.205.178`); the local egress was Durham, NC, US (`23.234.77.165`).
- No token was printed or stored in the repository; the source token and handoff tokens were kept in `~/.capy/work` with mode `600` and removed after the investigation.

### 11.3 Results

| Probe | Token | Result | Token health |
|---|---|---|---|
| Minimal checker (no XSP) | Source | `200` | `200` at +5s |
| UA only: Chrome 131 Windows | Handoff | `200` | `200` at +20s |
| `Sec-CH-UA` only: Chrome 131 Windows | Handoff | `200` | `200` at +20s |
| XSP `browser_version` only: `131.0.0.0` | Handoff | `200` | `200` at +20s |
| XSP `os` only: `Windows` / `10` | Handoff | `200` | `200` at +20s |
| XSP `client_build_number` only: `349522` | Handoff | `200` | `200` at +20s |
| XSP launch ID / launch signature / heartbeat only | Handoff | `200` | `200` at +20s |
| XSP `browser_user_agent` only: Chrome 131 Windows or Firefox UA | Handoff | `200` | `200` at +20s |
| Full coherent Chrome 131 Windows identity (UA, hints, XSP, TLS `chrome131`) | Handoff | `200` | `200` at +20s |
| Full Chrome 131 Windows identity with stale build `349522` | Handoff | `200` | `200` at +20s |
| XSP `browser` missing (minimal headers) | Handoff | `200` | `200` at +20s |
| XSP `browser` = `"Chrome"` control (minimal headers) | Handoff | `200` | `200` at +20s |
| XSP `browser` = `"Firefox"` (full headers) | Handoff | `200` | `401` at +5s |
| XSP `browser` = `"Firefox"` (minimal headers) | Handoff | `200` | `401` at +5s |
| XSP `browser` = `"Firefox"` (Gateway IDENTIFY) | Handoff | READY | `401` at +0s |
| XSP `browser` = `""` (minimal headers) | Handoff | `200` | `401` at +0s |
| IP change alone (Tokyo proxy, source XSP) | Handoff | `200` | `200` at +20s |
| IP + XSP `os=Windows` in one step (Tokyo proxy, REST) | Handoff | `200` | `200` at +20s |
| IP + XSP `os=Windows` in one step (Tokyo proxy, Gateway IDENTIFY) | Handoff | READY | `200` at +20s |

- The source token remained REST `200` after every probe.
- Invalidated handoff sessions disappeared from `/auth/sessions`; the source session remained.
- `/auth/sessions` kept the original Raleigh, NC location for the handoff sessions even after the Tokyo proxy requests.

### 11.4 Interpretation

- The confirmed binding field is `X-Super-Properties.browser`. A different non-empty value invalidates the token; an empty string also invalidates; a missing `browser` field is ignored.
- Invalidation is asynchronous relative to the probe: REST returns `200` and the token is `401` by +5s; Gateway IDENTIFY returns READY and the token is already `401` at +0s.
- UA, `Sec-CH-UA`, `browser_version`, `client_build_number`, launch ID, launch signature, heartbeat session ID, `browser_user_agent`, XSP `os` alone, a full coherent Chrome 131 Windows identity (same browser, same IP), and IP change alone did not invalidate the token in these tests.
- aamiaa's API-only report says changing XSP `os` and the IP address in the same step invalidates the token. This did not reproduce on handoff-minted tokens: REST and Gateway IDENTIFY via the Tokyo proxy both survived at +20s, and `/auth/sessions` did not record the Tokyo IP. It may require a login-minted token or a different session/IP signal; treat it as unverified.
- The user's minimal checker survived because it sent no `X-Super-Properties` at all. A checker that adds XSP with a different `browser` would return `200` and then kill the token.

### 11.5 Project integration

- Added `discord_identity/checker.py`:
  - `checker_headers(token, user_agent=..., locale=...)` — minimal header set (no XSP/cookies/fingerprint/hints/fetch metadata).
  - `check_token(token, ...)` — single `GET /users/@me`, returns `TokenCheckResult` (`status`, `ok`, `user`, `error`, `code`, `retry_after`), never returns the token.
  - `DEFAULT_CHECKER_USER_AGENT` — Chrome 131 Windows UA used by the observed checker.
- Added CLI `check`:
  - `python3 -m discord_identity check --token "$TOKEN" --confirm-live`
  - `--json`, `--user-agent`, `--locale`, `--timeout`; requires `--confirm-live`; never prints the token.
- Added `tests/test_checker.py` (14 tests): minimal header set, locale, token redaction, 200/401/429/network errors, no retry, CLI behavior, and non-empty XSP `browser` for all 60 profiles.
- Updated README.md / README.ja.md, AGENTS.md, REPORT.md / REPORT.ja.md. Python tests: 68; Worker tests: 89.

### 11.6 Limitations

- One source token/account (Chrome 159 macOS) and handoff-minted Chrome 159 macOS tokens; no login-minted cross-browser/cross-OS tokens.
- Observation window was +20s; longer-term effects were not tested.
- The IP-change test used a public SOCKS5 proxy; `/auth/sessions` did not record the proxy location, so the server may not have treated it as a session IP change.
- The source token was not used for destructive probes. The XSP `browser` result was confirmed on handoff tokens; login-minted tokens are expected to behave the same but were not destroyed to test it.
- No Brave/Edge/Firefox/Safari/Desktop source tokens were available. The `browser` field values for those profiles are covered by catalog tests, not live invalidation tests.

---

## 12. Exhaustive Token Invalidation and Workaround Research (2026-12-23/24)

### 12.1 Research question

After section 11 identified `X-Super-Properties.browser` as the confirmed invalidation trigger, this phase asked:

1. Which request fields, headers, endpoints, and Gateway payloads can invalidate a token, and which are safe?
2. What alternative workarounds exist (handoff, remote auth, one-time login, logout, etc.), and what are their limits?

### 12.2 Method

- **Source token:** user-supplied Chrome 159 macOS token. Used for health checks with its matching identity and for handoff creation; never used for destructive probes.
- **Sacrificial tokens:** handoff-minted tokens: Chrome 159 macOS (`h1`–`h7`, `b1`–`b8`), Chrome 131 Windows (`t_chrome131`), Firefox macOS (`t_firefox_mac`), and Android (`t_android`). Each destructive probe used a fresh token; the source token remained REST `200` throughout.
- **Health checks:** full matching identity at +0s/+5s/+20s; minimal headers (no XSP) for safe checks.
- **REST probes:** `GET /users/@me` with one field/header changed, or with minimal headers plus a custom XSP; endpoint matrix with minimal headers and with XSP `{"browser":"Chrome"}`.
- **Gateway probes:** `wss://gateway.discord.gg/?v=9&encoding=json`, HELLO op10 → IDENTIFY op2 → READY/close; binary zstd frames decoded for mobile profiles.
- **Handoff:** create/exchange with target profiles; target session checked via `/auth/sessions`; logout via `POST /auth/logout`.
- **Remote auth:** WebSocket `wss://remote-auth-gateway.discord.gg/?v=2`, RSA-OAEP 2048 handshake, nonce proof, `pending_remote_init` fingerprint check, mobile `POST /users/@me/remote-auth` and `/finish` (or `/cancel`), desktop `pending_ticket` decryption.
- **One-time login / error contracts:** unauthenticated `POST /auth/one-time-login` and `POST /auth/handoff/exchange` with dummy/missing fields.
- No token was printed or stored in the repository; tokens were kept in `~/.capy/work` with mode `600` and removed after the investigation.

### 12.3 Results

#### 12.3.1 XSP `browser` value matrix (Chrome 159 macOS handoff tokens)

| XSP `browser` value | Probe | Token health | Result |
|---|---|---|---|
| `"Chrome"` (matching) | REST 200 | 200 at +0/+5/+20s | survives |
| missing (no `browser` key) | REST 200 | 200 at +0/+5/+20s | survives |
| `""` | REST 200 | 401 at +0s | invalidated |
| `"chrome"` | REST 200 | 401 at +0s | invalidated |
| `"CHROME"` | REST 200 | 401 at +5s | invalidated |
| `"ChRoMe"` | REST 200 | 401 at +5s | invalidated |
| `"Chrome "` (trailing space) | REST 200 | 401 at +5s | invalidated |
| `" Chrome"` (leading space) | REST 200 | 401 at +5s | invalidated |
| `"Chromium"` | REST 200 | 401 at +5s | invalidated |
| `"Firefox"` | REST 200 | 401 at +5s | invalidated |
| `"Google Chrome"` | REST 200 | 401 at +0s | invalidated |
| `"Discord Client"` | REST 200 | 401 at +5s | invalidated |
| `null` | REST 200 | 401 at +5s | invalidated |
| `123` | REST 200 | 401 by +5s | invalidated |
| `true` | REST 200 | 401 by +5s | invalidated |
| duplicate keys `{"browser":"Chrome","browser":"Firefox"}` | REST 200 | 401 at +0s | invalidated (last wins) |
| duplicate keys `{"browser":"Firefox","browser":"Chrome"}` | REST 200 | 200 at +0/+5s | survives (last wins) |
| key case `{"Browser":"Chrome"}` | REST 200 | 200 at +0/+5s | survives (missing `browser` ignored) |
| extra nested fields | REST 200 | 200 at +0/+5s | survives |

- Any present value that is not exactly the source browser string invalidates the token. Matching is case-sensitive and whitespace-sensitive; non-string and `null` values also invalidate.
- A missing `browser` key is ignored. Malformed XSP (invalid base64, invalid JSON, JSON array/string/null/number, plain JSON, no padding, URL-safe base64, Unicode escape `\u0043hrome`) all survived; the server appears to ignore XSP it cannot parse.
- The probe itself returns 200; invalidation is asynchronous (observed at +0s or +5s).
- Cross-browser confirmation: a Firefox macOS handoff token (source browser `"Firefox"`) was invalidated at +0s by XSP `browser="Chrome"`; an Android handoff token (source browser `"Discord Android"`) was invalidated at +0s by XSP `browser="Chrome"`; a Safari macOS handoff token (source browser `"Safari"`) was invalidated at +5s by XSP `browser="Chrome"`; a Desktop Windows handoff token (source browser `"Discord Client"`) was invalidated at +5s by XSP `browser="Chrome"` (the original issue #954 scenario). The rule is symmetric across web, desktop, and mobile tokens.

#### 12.3.2 Other XSP fields and full identities

| Probe | Token health | Result |
|---|---|---|
| Max mismatch with `browser="Chrome"` and all other XSP fields mismatched/invalid (REST) | 200 at +0/+5/+20s | survives |
| Max mismatch with `browser="Chrome"` (Gateway IDENTIFY) | READY; 200 at +0/+5/+20s | survives |
| Minimal XSP `{"browser":"Chrome"}` | 200 at +0/+5/+20s | survives |
| Minimal XSP `{}` | 200 at +0/+5/+20s | survives |
| Minimal XSP `{"browser":"Chrome","os":"Windows"}` | 200 at +0/+5/+20s | survives |
| Minimal XSP `{"browser":"Chrome","os":"Windows","browser_version":"131.0.0.0","client_build_number":349522}` | 200 at +0/+5/+20s | survives |
| Full Firefox macOS identity with XSP `browser` forced to `"Chrome"` | 200 at +0/+5/+20s | survives |
| XSP `browser_version` only: `131.0.0.0` | 200 at +20s | survives |
| XSP `os` only: `Windows` / `10` | 200 at +20s | survives |
| XSP `client_build_number` only: `349522` | 200 at +20s | survives |
| XSP launch ID / launch signature / heartbeat only | 200 at +20s | survives |
| XSP `browser_user_agent` only: Chrome 131 Windows or Firefox UA | 200 at +20s | survives |
| Full coherent Chrome 131 Windows identity (UA, hints, XSP, TLS `chrome131`) | 200 at +20s | survives |
| Full Chrome 131 Windows identity with stale build `349522` | 200 at +20s | survives |

- Only `browser` matters. All other XSP fields, UA, `Sec-CH-UA`, browser version, build number, launch ID/signature, heartbeat session ID, and `browser_user_agent` can be mismatched without invalidating the token.

#### 12.3.2.1 Hybrid identity test (Firefox UA + XSP `browser="Chrome"`)

A handoff target was created with `get_profile("firefox-macos", browser="Chrome")`: Firefox 162 macOS UA, `Sec-CH-UA` absent, XSP `browser="Chrome"`, XSP `os="Mac OS X"`. The exchange succeeded (200) and the resulting token was tested:

| Probe | Result | Token health |
|---|---|---|
| Hybrid identity (Firefox UA + XSP `browser="Chrome"`) | REST 200 | 200 at +0/+5s |
| `/auth/sessions` latest `client_info` | `os=Mac OS X, platform=Chrome` | — |
| Gateway READY with hybrid identity | READY | 200 at +0/+5s |
| Minimal headers + XSP `browser="Chrome"` | REST 200 | 200 at +0/+5s |
| Minimal headers + XSP `{}` (missing `browser`) | REST 200 | 200 at +0/+5s |
| Full Chrome macOS identity (Chrome UA + XSP `browser="Chrome"`) | REST 200 | 200 at +0/+5s |
| Pure Firefox identity (Firefox UA + XSP `browser="Firefox"`) | REST 200 | 401 at +5s |

- The session platform was recorded as `Chrome` even though the UA was Firefox. The token was bound to the XSP `browser` string, not the UA. A Firefox UA with XSP `browser="Chrome"` survived; changing only the XSP `browser` to `"Firefox"` invalidated it at +5s.
- This confirms that the binding field is `X-Super-Properties.browser`; the UA is not the binding field. Matching the full profile is still recommended for coherence and anti-abuse safety.

#### 12.3.3 Minimal headers and UA matrix

Minimal headers = `Authorization`, `Accept`, `Accept-Language`, `User-Agent`, `X-Discord-Locale`, `X-Debug-Options`, `Content-Type`; no `X-Super-Properties`, cookies, fingerprint, client hints, or fetch metadata.

| UA | Probe | Token health | Result |
|---|---|---|---|
| Chrome 159 macOS (source) | 200 | 200 at +0/+5s | survives |
| Chrome 131 Windows | 200 | 200 at +0/+5s | survives |
| Chrome 160 Windows | 200 | 200 at +0/+5s | survives |
| Chrome 159 Linux | 200 | 200 at +0/+5s | survives |
| Chrome Android | 200 | 200 at +0/+5s | survives |
| Firefox macOS / Windows / Android | 200 | 200 at +0/+5s | survives |
| Safari macOS / iOS | 200 | 200 at +0/+5s | survives |
| Edge Windows / Android | 200 | 200 at +0/+5s | survives |
| Brave Windows | 200 | 200 at +0/+5s | survives |
| Opera Windows | 200 | 200 at +0/+5s | survives |
| Vivaldi Windows | 200 | 200 at +0/+5s | survives |
| Samsung Internet Android | 200 | 200 at +0/+5s | survives |
| Chrome iOS / Firefox iOS | 200 | 200 at +0/+5s | survives |
| Discord Desktop Windows / macOS | 200 | 200 at +0/+5s | survives |
| Discord Phoenix Windows | 200 | 200 at +0/+5s | survives |
| Discord Android / iOS | 200 | 200 at +0/+5s | survives |
| curl | 200 | 200 at +0/+5s | survives |
| Python-urllib | 403 (Cloudflare edge) | 200 at +0/+5s | token survives |
| empty UA | 200 | 200 at +0/+5s | survives |

- With no XSP, any UA is safe for token survival. Python-urllib's UA was rejected by Cloudflare with 403, but the token was not invalidated.

#### 12.3.4 Gateway IDENTIFY and upgrade headers

| Probe | Gateway result | Token health | Result |
|---|---|---|---|
| Full source IDENTIFY (control) | READY | 200 at +0/+5s | survives |
| `properties={"browser":"Chrome"}` | READY | 200 at +0/+5s | survives |
| `properties={}` | READY | 200 at +0/+5s | survives |
| `properties` missing | op9 INVALID_SESSION | 200 at +0/+5s | survives |
| `properties={"browser":"Chrome","os":"Windows"}` | READY | 200 at +0/+5s | survives |
| `properties={"browser":"Chrome","os":"Windows","browser_version":"131.0.0.0","client_build_number":349522}` | READY | 200 at +0/+5s | survives |
| `properties={"browser":"Chrome","os":"Android"}` / `"iOS"` / `"Linux"` | READY | 200 at +0/+5s | survives |
| `properties={"browser":"Chrome"}` with no `client_state` / no `qos_token` / no `presence` / none of them | READY | 200 at +0/+5s | survives |
| `capabilities=0` | READY | 200 at +0/+5s | survives |
| `compress=false` | READY | 200 at +0/+5s | survives |
| `client_state={}` / `client_state={"guild_versions":{}}` | READY | 200 at +0/+5s | survives |
| token-only payload `{"op":2,"d":{"token":...,"properties":{"browser":"Chrome"}}}` | READY | 200 at +0/+5s | survives |
| token-only + `compress=false` / `capabilities` / `presence` / `qos_token` / `client_state` / all | READY | 200 at +0/+5s | survives |
| `properties={"browser":"chrome"}` (lowercase) | READY | 401 at +0s | invalidated |
| Gateway upgrade headers: Firefox UA/no hints, Chrome 131 Windows UA, no UA, no Origin, no hints, no Accept-Language, Origin-only minimal headers (all with `properties={}`) | READY | 200 at +0/+5s | survives |
| Gateway IDENTIFY with `browser` missing | READY | 200 at +0/+5s | survives |

- Gateway IDENTIFY follows the same `properties.browser` rule. All other IDENTIFY fields and upgrade headers are optional for token survival. A missing `properties` object returns op9 INVALID_SESSION but does not invalidate the token.

#### 12.3.5 REST endpoints, headers, and auth variants

- With minimal headers (no XSP) and with XSP `{"browser":"Chrome"}`, the following returned 200: `/users/@me`, `/users/@me/guilds`, `/users/@me/settings`, `/auth/sessions`, `/users/@me/connections`, `/users/@me/relationships`, `/users/@me/channels`, `/users/@me/affinities/guilds`, `/users/@me/consent`, `/users/@me/library`, `/users/@me/notes`. `/users/@me/applications` returned 404. All tokens survived.
- Header variants that survived: invalid `X-Fingerprint`, invalid `Cookie`, invalid `X-Installation-ID`, invalid timezone, locale `ja`, `Origin`/`Referer` example.com, `Sec-Fetch-Site: cross-site`, invalid `X-Debug-Options`, invalid `X-Context-Properties`, invalid `X-Routing-Key`, invalid `X-Discord-TC`, `X-Failed-Requests`, `Content-Type: text/plain`, `Accept: application/json`, `Accept-Encoding: identity`.
- Auth variants: `Authorization: Bot <token>` → 401, token survives; `Authorization: Bearer <token>` → 401, token survives; trailing space → 200, token survives; missing `Authorization` → 401, token survives.

#### 12.3.6 Handoff targets and contract

| Target | Create | Exchange | REST | Gateway | Session `client_info` | Logout |
|---|---|---|---|---|---|---|
| `chrome-windows` (Chrome 131 Windows) | 200 | 200 | 200 | READY | os=Windows, platform=Chrome, location=Raleigh | 204; token 401 after; source 200 |
| `discord-android` | 200 | 200 | 200 | READY (zstd binary decoded) | os=Android, platform=Discord Android, location=Raleigh | not tested (token used for mismatch test) |
| `firefox-macos` | 200 | 200 | 200 | READY | os=Mac OS X, platform=Firefox, location=Dubai | not tested (token used for mismatch test) |
| `safari-macos` | 200 | 200 | 200 | READY | os=Mac OS X, platform=Safari, location=Dubai | not tested (token used for mismatch test) |
| `discord-desktop-stable-windows` | 200 | 200 | 200 | READY | os=Windows, platform=Discord Client, location=Dubai | not tested (token used for mismatch test) |
| `discord-phoenix-stable-windows` | 200 | 200 | 200 | READY | os=Windows, platform=Discord Client, location=Raleigh | not tested (token used for mismatch test) |
| `discord-phoenix-development-windows` | 200 | 200 | 200 | READY | os=Windows, platform=Discord Client, location=Raleigh | not tested (token used for mismatch test) |
| `discord-desktop-stable-macos` | 200 | 200 | 200 | READY | os=Mac OS X, platform=Discord Client, location=Raleigh | not tested (token used for mismatch test) |
| `edge-windows` | 200 | 200 | 200 | READY | os=Windows, platform=Edge, location=Raleigh | not tested (token used for mismatch test) |
| `chrome-android` | 200 | 200 | 200 | READY | os=Android, platform=Android Chrome, location=Raleigh | not tested (token used for mismatch test) |
| `discord-ios` | 200 | 200 | 200 | READY | os=iOS, platform=Discord iOS, location=Raleigh | not tested (token used for mismatch test) |
| `brave-windows` | 200 | 200 | 200 | READY | os=Windows, platform=Chrome, location=Raleigh | not tested (token used for mismatch test) |
| `opera-windows` | 200 | 200 | 200 | READY | os=Windows, platform=Opera, location=Raleigh | not tested (token used for mismatch test) |
| `samsung-internet-android` | 200 | 200 | 200 | READY | os=Android, platform=Android Chrome, location=Raleigh | not tested (token used for mismatch test) |
| `firefox-android` | 200 | 200 | 200 | READY | os=Android, platform=Android Firefox, location=Raleigh | not tested (token used for mismatch test) |
| `safari-ios` | 200 | 200 | 200 | READY | os=iOS, platform=Mobile Safari, location=Raleigh | not tested (token used for mismatch test) |

- Handoff create with minimal headers (no XSP) succeeded (200). Create does not require XSP.
- Handoff exchange requires `Content-Type: application/json`; missing/wrong content type → 400 code 50035 `CONTENT_TYPE_INVALID`; missing fields → 400 code 50035 `BASE_TYPE_REQUIRED`; invalid token → 400 code 50035 `TOKEN_INVALID`; exchange ignores an `Authorization` header.
- Handoff tokens are single-use, IP-bound, and short-lived: tokens created at 20:59:23Z and 21:13:39Z returned `TOKEN_EXPIRED` at 20:59:56Z (33s) and 21:13:54Z (15s). Create a fresh handoff token immediately before exchange. Create has a short rate limit (`retry_after` 0.3s on rapid repeats); exchange is rate-limited by a shared Discord resource (`429` code `40062`, `retry_after` 5.0 but cooldown can last minutes).
- Android token: matching XSP `browser="Discord Android"` survived; missing `browser` survived; full Android identity survived. Android → Chrome handoff create succeeded; exchange hit 429.
- Firefox token: matching XSP `browser="Firefox"` survived; missing `browser` survived; full Firefox identity survived; XSP `browser="Chrome"` invalidated at +0s. Firefox → Chrome handoff create succeeded; exchange hit 429.
- Safari token: matching XSP `browser="Safari"` survived; missing `browser` survived; full Safari identity survived; XSP `browser="Chrome"` invalidated at +5s.
- Desktop Windows token: matching XSP `browser="Discord Client"` survived; missing `browser` survived; full Desktop identity survived; XSP `browser="Chrome"` invalidated at +5s (the original issue #954 scenario).
- Phoenix Windows token: matching XSP `browser="Discord Client"` survived; missing `browser` survived; different `browser_user_agent` survived; XSP `browser="Chrome"` invalidated at +5s.
- Phoenix Development Windows token: matching XSP `browser="Discord Client"` survived; missing `browser` survived; different `browser_user_agent` survived; XSP `browser="Chrome"` invalidated at +0s.
- Desktop macOS token: matching XSP `browser="Discord Client"` survived; missing `browser` survived; different `browser_user_agent` survived; XSP `browser="Chrome"` invalidated at +0s.
- Edge Windows token: matching XSP `browser="Edge"` survived; missing `browser` survived; different `browser_user_agent` survived; XSP `browser="Chrome"` invalidated at +5s.
- Chrome Android token: matching XSP `browser="Android Chrome"` survived; missing `browser` survived; different `browser_user_agent` survived; XSP `browser="Chrome"` invalidated at +0s.
- Discord iOS token: matching XSP `browser="Discord iOS"` survived; missing `browser` survived; different `browser_user_agent` survived; XSP `browser="Chrome"` invalidated at +5s.
- Brave Windows token: matching XSP `browser="Chrome"` survived; missing `browser` survived; different `browser_user_agent` survived; XSP `browser="Firefox"` invalidated at +20s.
- Opera Windows token: matching XSP `browser="Opera"` survived; missing `browser` survived; different `browser_user_agent` survived; XSP `browser="Chrome"` invalidated at +5s.
- Samsung Internet Android token: matching XSP `browser="Android Chrome"` survived; missing `browser` survived; different `browser_user_agent` survived; XSP `browser="Chrome"` invalidated at +0s.
- Firefox Android token: matching XSP `browser="Android Firefox"` survived; missing `browser` survived; different `browser_user_agent` survived; XSP `browser="Chrome"` invalidated at +0s.
- Safari iOS token: matching XSP `browser="Mobile Safari"` survived; missing `browser` survived; different `browser_user_agent` survived; XSP `browser="Chrome"` invalidated at +0s.
- Earlier Chrome 142 chain (section 4.4): Chrome 142 → Desktop → Firefox → Edge → iPhone → Android all succeeded, each token REST 200 at +20s.

#### 12.3.7 Remote auth, one-time login, and logout

- **Remote auth:** WebSocket handshake, nonce proof, `pending_remote_init` fingerprint check, mobile `POST /users/@me/remote-auth` (200), `pending_ticket` decryption, and `POST /users/@me/remote-auth/cancel` (204; desktop receives `cancel`) all worked. `POST /users/@me/remote-auth/finish` returned `401` code `60003` "Two factor is required for this operation" with `mfa.methods=[{"type":"password"}]` for both the Chrome 159 macOS source token and the Android handoff token.
  - With the account password (used only for this test; not stored in the repository), `POST /mfa/finish` with `{"ticket": <mfa.ticket>, "mfa_type": "password", "data": <password>}` returned `200` with an MFA JWT (`token`, length 306) and set `__Secure-recent_mfa`, `__dcfduid`, `__sdcfduid`, and `_cfuvid` cookies.
  - Retrying `POST /users/@me/remote-auth/finish` with `X-Discord-MFA-Authorization: <MFA JWT>` returned `204`; the desktop received `pending_login` with a ticket.
  - `POST /users/@me/remote-auth/login` with that ticket returned `400` with `captcha_key: ["captcha-required"]`, `captcha_service: "hcaptcha"`, `captcha_sitekey`, `captcha_session_id`, `captcha_rqdata`, and `captcha_rqtoken`. The same `400` captcha response occurred with Desktop and Chrome identities, with and without the MFA cookies/header. Remote auth is therefore blocked at the final ticket exchange by hCaptcha; the password alone is not sufficient to mint a token without solving the captcha.
  - **hCaptcha solving with NoneCap:** NoneCap (`hcaptcha` and `hcaptcha_enterprise`) returned `P1_` tokens, a solver UA, and `resp_key` for the live challenge. Discord did not accept the tokens:
    - Solver UA != client UA → retry returned `400` with a new captcha challenge (`captcha_key: ["captcha-required"]`, new `captcha_sitekey`/`captcha_session_id`/`captcha_rqdata`/`captcha_rqtoken`); the ticket stayed valid for that retry.
    - Solver UA == client UA → retry returned `404` code `20042` `Invalid remote authentication ticket`; the ticket was invalidated.
    - A second failed captcha attempt on the same ticket returned `404` code `20042`.
    - Flows that completed the MFA path (`401` 60003 → `/mfa/finish` → `204` with `X-Discord-MFA-Authorization`) kept the ticket valid for the first captcha retry. Flows where `remote-auth/finish` returned `204` without an MFA challenge (after the source identity had acquired `__Secure-recent_mfa` from a previous flow) returned `404` on the captcha retry.
    - The ticket is bound to the remote-auth WebSocket/desktop IP: proxying only the login request (not the WebSocket) returned `404`; proxying both the WebSocket and the login kept the ticket valid (`400` new captcha).
    - NoneCap's `hcaptcha_enterprise` solves require a stable proxy exit IP; Discord binds the token to the solve IP. Attempts with a shared residential proxy/tunnel (same exit IP for solve and submit) still returned `400` new captcha or `404`, and NoneCap reported `proxy_session_refused` warnings after rejected tokens.
    - Tested with fresh tickets, MFA, minimal headers and full XSP, Desktop Linux/Chrome/Desktop Windows identities, `hcaptcha`/`hcaptcha_enterprise`, and `https://discord.com/`. Remote auth still cannot mint a token without a captcha solution Discord accepts.
  - `POST /auth/sessions/logout` with a dummy session hash returned `401` code `60003`; `/mfa/finish` returned `200`; retrying with the MFA header and the dummy hash returned `500` code `0` (invalid hash). With a real handoff-session hash (`id_hash` from `GET /auth/sessions`), the same flow returned `204`; the handoff token became `401`, the source token stayed `200`, and the target session disappeared from `/auth/sessions` (9 → 8 sessions).
- **One-time login:** `POST /auth/one-time-login` with a dummy/empty/number ticket → 400 code `20049` "Invalid one time login ticket"; missing/null ticket → 400 code `50035` `BASE_TYPE_REQUIRED`. A valid ticket comes from the email forgot-password flow for accounts without MFA; not usable without email access.
- **Logout:** `POST /auth/logout` with a handoff token → 204; that token became 401; the source token stayed 200. `POST /auth/sessions/logout` → 401 code `60003` "Two factor is required for this operation" with password method; with the password, `/mfa/finish` returns 200 and the MFA header elevates the request. A dummy session hash returned 500, but a real handoff-session hash returned 204: the handoff token became 401, the source token stayed 200, and the target session was removed from `/auth/sessions`.

### 12.4 Interpretation

- The only confirmed token-invalidation trigger in this research is a present `X-Super-Properties.browser` value that is not exactly the token's source browser string. The match is case-sensitive and whitespace-sensitive; `""`, non-string, and `null` values invalidate. A missing `browser` key is ignored, and malformed XSP is ignored.
- The binding is the XSP `browser` string, not the UA: a Firefox UA with XSP `browser="Chrome"` survived and was recorded as `platform=Chrome`; changing only the XSP `browser` to `"Firefox"` invalidated it at +5s. Matching the full profile is still recommended for coherence and anti-abuse safety.
- Everything else tested — UA, `Sec-CH-UA`, `browser_version`, `client_build_number`, launch ID/signature, heartbeat session ID, `browser_user_agent`, XSP `os`, IP change, cookies, fingerprint, installation ID, timezone, locale, fetch metadata, debug/context/routing headers, content-type/accept/accept-encoding, auth scheme variants, malformed XSP, duplicate keys (last wins), key case — did not invalidate the token.
- Gateway IDENTIFY follows the same rule: only `properties.browser` matters; all other IDENTIFY fields and upgrade headers are optional for token survival. Missing `properties` returns op9 INVALID_SESSION but does not invalidate.
- Minimal headers with no XSP are safe with any UA. This is the basis of `checker_headers()` / `check_token()`.
- Handoff is the main workaround. Create works with the source token (even minimal headers); exchange with a target identity mints a token bound to the target's XSP `browser`; the target session appears in `/auth/sessions` with the target OS/platform. Handoff tokens are single-use, IP-bound, short-lived (observed `TOKEN_EXPIRED` at 15s and 33s; create a fresh token immediately before exchange), and exchange is rate-limited by a shared resource (`40062`).
- Remote auth is not a passwordless workaround for this account: finish requires the account password (`60003`). With the password, `/mfa/finish` and `remote-auth/finish` succeed (204), but the final `POST /users/@me/remote-auth/login` requires hCaptcha (`400 captcha-required`). NoneCap solved the challenge, but Discord rejected the tokens (solver UA mismatch → `400` new captcha; solver UA match → `404` `20042` invalid ticket), so remote auth remains blocked in practice. One-time login requires an email ticket. `/auth/sessions/logout` also requires the password (MFA elevation works; a real handoff-session hash returns 204 and invalidates only that session's token). `POST /auth/logout` only invalidates the token used.
- Token survival is not the same as undetectable behavior. Minimal headers/no XSP may look like credential replay to anti-abuse systems, and handoff target sessions are visible in `/auth/sessions`. The results describe token invalidation, not a guarantee against account-level enforcement.

### 12.5 Project integration

- `discord_identity/checker.py` and CLI `check` (section 11) implement the minimal safe check.
- Added `minimal_headers=True` to `create_handoff_token()` and `source_minimal_headers=True` to `handoff_identity()`: the create request uses `checker_headers()` (no `X-Super-Properties`, cookies, fingerprint, client hints, or fetch metadata) while the identity is still used for TLS. Added CLI `--minimal-headers` on `handoff create|flow`.
- Added `tests/test_handoff.py` cases for the minimal header set and the CLI flag; Python tests are now 70 (Worker 89).
- This section and the README/AGENTS updates document the full condition matrix, handoff contract, remote auth/one-time login limits, and rate-limit behavior.

### 12.6 Limitations

- One source token/account (Chrome 159 macOS) and handoff-minted tokens; no login-minted cross-browser/cross-OS tokens.
- Handoff exchange was rate-limited by a shared Discord resource (`40062`) for much of the session; Chrome 131 Windows, Firefox macOS, Safari macOS, Desktop Windows, and Android targets were fully verified in the first phase. Later, after the cooldown, Phoenix stable/development Windows, Desktop macOS, Edge Windows, Chrome Android, Discord iOS, Brave Windows, Opera Windows, Samsung Internet Android, Firefox Android, and Safari iOS were also fully verified. The earlier Chrome 142 chain (section 4.4) verified Desktop, Firefox, Edge, iPhone, and Android targets.
- The remote auth finish test used the Chrome 159 macOS source token and an Android handoff token; both required the account password. With the password, `/mfa/finish` and `remote-auth/finish` succeeded (204), but the final `remote-auth/login` was blocked by hCaptcha (`400 captcha-required`) for both Desktop and Chrome identities, with and without MFA cookies/header. NoneCap solved the hCaptcha challenge, but Discord rejected the tokens (solver UA mismatch → `400` new captcha; solver UA match → `404` `20042` invalid ticket; details in 12.3.7). A login-minted mobile token might behave differently, but no such token was available.
- The handoff token expiry was observed at 15s and 33s; the exact TTL was not measured more precisely because exchange was rate-limited.
- The source token was not used for destructive probes. The XSP `browser` result was confirmed on handoff tokens; login-minted tokens are expected to behave the same but were not destroyed to test it.
- Anti-abuse/account-level enforcement was not tested; only token validity was measured.

---

## Appendix A: Main API Response Fields

| Field | Description |
|---|---|
| `profile` | Effective profile description (after UA derivation) |
| `identity` | locale, timezone, app_state, launch ID, launch signature, heartbeat session ID, device vendor ID, installation ID, fingerprint, initialization timestamp |
| `properties` | X-Super-Properties object (after XSP overrides) |
| `encoded` | Base64-encoded XSP |
| `headers` | REST headers (no `Authorization` / `Cookie`) |
| `gateway.url` | Gateway URL |
| `gateway.headers` | Gateway upgrade headers |
| `gateway.identify` | IDENTIFY payload (no `d.token`) |
| `gateway.qos_heartbeat` | OP40 QoS heartbeat payload |
| `gateway.time_spent` | OP41 time-spent payload |
| `tls_impersonate` | TLS impersonation target |
| `tls` | Per-backend TLS impersonation targets, recommended backend/target, and priority |
| `metadata` | token-free state, profile_source, override state |

## Appendix B: Main Error Codes

| Status | Error | Meaning |
|---|---|---|
| 400 | `tokens_not_accepted` | Token / cookie fields were supplied |
| 400 | `profile_required` | Neither profile nor user_agent was supplied |
| 400 | `invalid_option` | Invalid option / XSP |
| 400 | `invalid_json` | POST body is not JSON |
| 400 | `USER_AGENT_MISMATCH` | profile and user_agent do not match |
| 400 | `UNSUPPORTED_USER_AGENT` | Could not derive a profile from UA |
| 404 | `PROFILE_NOT_FOUND` | Unknown profile |
| 405 | `method_not_allowed` | Unsupported method |
| 413 | `body_too_large` | POST body too large |

## Appendix C: Profile Categories

| Kind | Count | Examples |
|---|---:|---|
| web | 30 | chrome-windows, brave-windows, edge-windows, firefox-windows, safari-macos, safari-ios, samsung-internet-android, chrome-ios, firefox-ios |
| desktop | 24 | discord-desktop-{stable,ptb,canary,development}-{windows,macos,linux}, discord-phoenix-* |
| mobile_app | 6 | discord-android, discord-android-beta, discord-android-canary, discord-android-samsung, discord-ios, discord-ipad |
| Total | 60 | |

---

## Change Log

- 2026-12-21: Initial version. Documented unauthenticated API contract, Chrome 142 real-token handoff, chained handoff, API arbitrary UA / XSP support, and test results.
- 2026-12-21: Added 9-token verification. T1 401; T2–T9 eight accounts completed same-profile / 5-hop chained handoff; source Gateway READY 8/8; T2 target Gateway Edge / Android op9; wrong key and rate limit (retry_after 3595.758s).
- 2026-12-21: Added live arbitrary UA / XSP API verification (981 checks, 0 failures), latent bug fixes (Python `get_profile` overrides, Worker XSP sync / validation / QoS / gatewayUrl guards), and test counts (Python 39 / Worker 87).
- 2026-12-21: Added follow-up verification after the rate limit reset: T1–T9 REST 200; fresh direct Edge/Android handoffs both Gateway READY; +20s/+60s stability passed for Edge/Android; handoff token reuse returned 429 (`retry_after` 1.451s then 3596.615s), not 400 `TOKEN_INVALID`.
- 2026-12-21: Added multi-backend TLS impersonation: `impit` preferred under `auto` where supported, plus `curl_cffi`, `primp`, `rnet`, `wreq`, and `tls_client`; integrated into handoff, seeding, apex, science submit, bootstrap, and CLI; all six backends reached HTTP/2 and Chrome 142 matched the same JA4; Python tests now 54.
- 2026-12-21: Moved the public API under `/api` and added a docs-style landing page at `/`; legacy `/v1/*` paths redirect to `/api/v1/*` with `308`.
- 2026-12-21: Added Chrome version drift investigation (Chrome 148 → 149): public sources reviewed, provided-token verification (Chrome 142→143/149, handoff-minted Chrome 148→149, partial XSP/UA version mismatches) all returned REST 200 and Gateway READY; exact identities remained 200 at +10s.
- 2026-12-21: Added `tls` impersonation metadata to the public API (`/api/v1/tls/:profile`, and in identity/properties/profile-detail responses) with per-backend targets and recommended backend; Cloudflare Workers cannot change their own TLS fingerprint, so the API exposes targets for the local Python `create_tls_session()`.
- 2026-12-21: Re-ran the Chrome version drift matrix with `impit` TLS impersonation: REST 200, Gateway READY, exact identities 200 at +10s, T1–T9 all alive; Chrome 148/149 map to `chrome142` under `impit` (no `chrome146` identifier); occasional transient Gateway `op9` on rapid repeated IDENTIFY resolved on retry.
- 2026-12-21: Added full OS/platform coverage to the public API and landing page: `/api/v1/platforms`, `/api/v1/platforms/:platform` (Windows 15, macOS 16, Linux 15, Android 9, iOS 5; 60 total), platform aliases (`mac`/`osx`/`darwin`/`win`/`iphone`/`ipad`), `facets` + filter validation on `/api/v1/profiles`, OS-specific examples in `/api`, and a `Platforms & OS` selector with dynamic per-OS profile browser on `https://mee.bar/`; Worker tests 89. Deployed Worker version `4b2955aa-6cfa-466d-b315-706d19003301`. Live verification: all 60 profiles × identity/properties/tls = 180 requests, 0 failures; all platform endpoints/aliases/filters/errors and UA derivation across Windows/macOS/Linux/Android/iOS passed; headless Chrome confirmed all 5 OS tabs render correct profile counts (15/16/15/9/5) with no console errors.
- 2026-12-23: Added token invalidation condition investigation (section 11). A Chrome 159 macOS token survived a minimal Chrome 131 Windows checker without `X-Super-Properties`; controlled handoff-token probes showed `X-Super-Properties.browser` mismatch (including `""`) invalidates the token within seconds (REST returns 200 first; Gateway IDENTIFY returns READY first), while UA/client-hints/version/build/launch/signature/XSP `os`/IP-only mismatches did not. Added `discord_identity/checker.py`, CLI `check`, `tests/test_checker.py`, and docs; Python tests 68, Worker tests 89.
- 2026-12-23/24: Added exhaustive invalidation/workaround research (section 12). Confirmed XSP `browser` exact-match rule across Chrome, Firefox, Safari, Desktop, Phoenix, Edge, Brave, Opera, Samsung Internet, Android, and iOS handoff tokens (case/whitespace/non-string/null/empty invalidate; missing/malformed XSP ignored; duplicate keys last-wins); minimal headers survived 20+ UAs; Gateway IDENTIFY only checks `properties.browser`; REST endpoints/header/auth variants survived; handoff targets Chrome 131 Windows, Firefox macOS, Safari macOS, Desktop Windows, Android, Phoenix stable/development Windows, Desktop macOS, Edge Windows, Chrome Android, Discord iOS, Brave Windows, Opera Windows, Samsung Internet Android, Firefox Android, and Safari iOS verified with REST + Gateway READY + session `client_info`; hybrid Firefox UA + XSP `browser="Chrome"` survived and recorded `platform=Chrome`, confirming the binding is XSP `browser` not UA; handoff tokens are single-use, IP-bound, short-lived (observed `TOKEN_EXPIRED` at 15s/33s), and exchange is shared-resource rate-limited (`40062`); remote auth finish requires the account password (`60003`) even with an Android handoff token; with the password, `/mfa/finish` and `remote-auth/finish` succeed (204) but the final `remote-auth/login` is blocked by hCaptcha (`400 captcha-required`); NoneCap solved the challenge but Discord rejected the tokens (solver UA mismatch → `400` new captcha; solver UA match → `404` `20042` invalid ticket); one-time login requires an email ticket (`20049`); `POST /auth/logout` invalidates only that token; `POST /auth/sessions/logout` requires the password and a real handoff-session hash returns `204` (source stays `200`). Added `minimal_headers` option to handoff create and `--minimal-headers` CLI flag; updated README/AGENTS/REPORT; Python tests 70, Worker tests 89.
