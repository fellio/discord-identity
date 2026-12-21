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
| Python | `python3 -m compileall -q .` + `python3 -m unittest discover -s tests -v` | **54 tests passed** |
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
