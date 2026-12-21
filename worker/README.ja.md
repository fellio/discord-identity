# discord-identity-api (Cloudflare Workers)

[English](README.md) | [日本語](README.ja.md)

Discord のクライアント identity / `X-Super-Properties` / REST・Gateway ヘッダーを返す、**API キー不要・Discord token 不要**の公開 API です。`api.sockets.lol` や `cordapi.dolfi.es` のように、呼び出し側が token を持たなくても identity 情報を取得できます。

ドキュメントページ: `https://mee.bar/`  
API ベース URL: `https://mee.bar/api`

## 重要な設計

- **API キー不要**: 呼び出しに認証は不要です。
- **Discord token / Cookie を扱わない**:
  - `Authorization` と `Cookie` はレスポンスに含めません。
  - query / JSON body に `token`、`authorization`、`cookie(s)`、`access_token`、`handoff_token` などが含まれていた場合は `400` で拒否します。
  - `/auth/handoff` のように Discord token が必要な機能はこの Worker には置きません。
- **ステートレス**: 1リクエストごとに identity を生成します。同じセッションを複数リクエストで使う場合は、レスポンスの `identity` フィールド（`client_launch_id`、`launch_signature`、`client_heartbeat_session_id`、`device_vendor_id` など）を次のリクエストの query / body に渡してください。
- **profile カタログ**: Python 版 `discord_identity` の 60 profile と alias を `src/profiles.js` に export しています。
- **主要 OS すべてに対応**: Windows 15、macOS 16、Linux 15、Android 9、iOS 5 の計 60 profile。platform フィルタは `mac`、`osx`、`darwin`、`win`、`iphone`、`ipad` などの alias を受け付けます。

## エンドポイント

| Method | Path | 内容 |
|---|---|---|
| `GET` | `/` | ランディング/ドキュメントページ（OS 別 profile ブラウザ付き） |
| `GET` | `/api` | API 情報とエンドポイント一覧 |
| `GET` | `/api/v1/health` | ヘルスチェック |
| `GET` | `/api/v1/platforms` | OS 一覧: profile 数、kind、family、profile ID、サンプル（`?platform=` も可） |
| `GET` | `/api/v1/platforms/:platform` | OS 別 profile 一覧: `windows`、`macos`、`linux`、`android`、`ios`（alias 可） |
| `GET` | `/api/v1/profiles` | profile 一覧（`facets` 付き）。`?kind=web\|desktop\|mobile_app`、`?platform=macos`、`?family=chrome` で絞り込み（不正値は `400 invalid_filter`） |
| `GET` | `/api/v1/profiles/:profile` | profile 詳細（alias 可） |
| `GET` | `/api/v1/tls/:profile` | バックエンド別 TLS 偽装ターゲット（`?profile=` も可） |
| `GET` / `POST` | `/api/v1/properties/:profile` | `properties` / `encoded` / `headers` / `gateway_headers` など（`/api/v2/properties/:profile` も同じ） |
| `GET` / `POST` | `/api/v1/identity/:profile` | identity 全体（REST headers、Gateway headers、IDENTIFY、QoS、time-spent など） |
| `GET` / `POST` | `/api/v1/identity` | `?profile=` または body の `profile` で指定 |
| `GET` / `POST` | `/api/v1/properties` | `?profile=` または body の `profile` で指定 |

`profile` は ID でも alias でも指定できます（例: `iphone` → `discord-ios`、`desktop-stable` → `discord-desktop-stable-windows`）。旧 `/v1/*` パスは `308` で `/api/v1/*` にリダイレクトされます。

### 例

```bash
# Chrome Windows の identity を取得
curl -s https://mee.bar/api/v1/identity/chrome-windows | jq

# 他 OS の identity
curl -s https://mee.bar/api/v1/identity/chrome-macos | jq
curl -s https://mee.bar/api/v1/identity/chrome-linux | jq
curl -s https://mee.bar/api/v1/identity/chrome-android | jq
curl -s https://mee.bar/api/v1/identity/safari-ios | jq

# OS 一覧と OS 別 profile 一覧
curl -s https://mee.bar/api/v1/platforms | jq
curl -s https://mee.bar/api/v1/platforms/macos | jq .platform
curl -s 'https://mee.bar/api/v1/profiles?platform=linux&kind=desktop' | jq .profiles[].id

# Desktop の properties（cordapi 風）
curl -s https://mee.bar/api/v1/properties/discord-desktop-stable-windows | jq
curl -s https://mee.bar/api/v1/properties/discord-desktop-stable-macos | jq

# alias とフィルタ
curl -s 'https://mee.bar/api/v1/profiles?kind=desktop&platform=windows' | jq
curl -s https://mee.bar/api/v1/identity/standard-linux | jq
curl -s https://mee.bar/api/v1/identity/android | jq
curl -s https://mee.bar/api/v1/identity/iphone | jq

# セッション ID を固定して一貫した identity を再取得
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

# 任意 UA から profile を導出（Chrome 142 の例）
curl -s -X POST https://mee.bar/api/v1/identity \
  -H 'content-type: application/json' \
  -d '{
    "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36",
    "xsp": {"custom_field": "value"}
  }' | jq
```

### オプション

`GET` は query、`POST` は JSON body で指定します。

| Field | 内容 |
|---|---|
| `locale` | `ja` / `en-US` など |
| `timezone` | `Asia/Tokyo` など |
| `app_state` | `focused` / `unfocused` / `active` / `inactive` |
| `launch_id` | `client_launch_id`（UUID） |
| `launch_signature` | web/desktop は UUID、mobile は数値文字列 |
| `heartbeat_session_id` | `client_heartbeat_session_id`（30分ごとに呼び出し側でローテーション） |
| `device_vendor_id` | mobile の `device_vendor_id` |
| `installation_id` | `X-Installation-ID` と IDENTIFY `installation_id` |
| `fingerprint` | `X-Fingerprint` |
| `initialization_timestamp` | OP41 `time_spent` 用の Unix ms（省略時は現在時刻） |
| `user_agent` | 任意の User-Agent。`profile` 省略時は UA から profile を導出 |
| `xsp` / `super_properties` | X-Super-Properties の上書き（JSON object または JSON 文字列） |
| `xsp_b64` | base64 エンコードされた XSP JSON |
| `tls_impersonate` | 返す `tls_impersonate` の上書き |

## レスポンス例（`/api/v1/identity/chrome-windows`）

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

`headers` と `gateway.identify.d` には `Authorization` / `token` を含めません。呼び出し側でローカルに付与してください。

## 任意 UA / XSP 対応

- `profile` を省略して `user_agent` だけを渡すと、UA から一致する profile を導出します。
  - Chrome / Edge / Opera / Samsung Internet / Firefox / Safari / Chrome iOS / Firefox iOS
  - Discord Desktop（Electron）/ Phoenix
  - Discord Android / iOS アプリ
  - Chrome 142 のようなカタログ外バージョンも、UA のバージョン・client hints・TLS target を再計算します。
- `profile` と `user_agent` を両方渡す場合は、kind / family / platform が一致している必要があります。一致しない場合は `400 USER_AGENT_MISMATCH` になります。
  - Brave / Vivaldi / Chromium は UA だけでは判別できないため、`profile` を明示するとブランド（Brave など）を保持したままバージョンだけ更新できます。
- `xsp` / `super_properties` / `xsp_b64` で XSP の任意フィールドを上書きできます。上書きは `properties`、`encoded`、`headers["X-Super-Properties"]`、`gateway.identify.d.properties` に反映されます。
  - `xsp` に `browser_user_agent` があり `user_agent` が未指定の場合は、その値を UA として profile 導出にも使用します。
  - `__proto__` / `prototype` / `constructor` キーは拒否します。
  - `client_launch_id`、`launch_signature`、`client_heartbeat_session_id`、`client_app_state`、`system_locale`、`device_vendor_id` などの session fields も `identity` オブジェクトと headers に同期されます。
- `user_agent` を明示した場合、レスポンスの `metadata` に `profile_source` / `user_agent_overridden` / `xsp_overridden` が入ります。
- UA だけでは判別できないもの（Brave / Vivaldi / Chromium のブランド、Desktop の release channel、iPad の OS version など）は `profile` を明示してください。未知の UA を `profile` 付きで渡した場合は UA 文字列のみ上書きされ、ブラウザバージョンや client hints は profile の値のままです。

## TLS 偽装メタデータ

identity / properties / profile 詳細のレスポンスには、バックエンド別の TLS 偽装ターゲットを含む `tls` オブジェクトが入ります。単独でも取得できます:

```bash
curl -s https://mee.bar/api/v1/tls/chrome-windows | jq .tls
```

- `profile_target`: `curl_cffi` が使うカタログ上の `tls_impersonate` 値。
- `recommended_backend` / `recommended_target`: `auto` 選択（対応する profile では `impit`、それ以外は `curl_cffi`）。
- `backends`: `{ curl_cffi, impit, primp, rnet, wreq, tls_client }` のターゲット。非対応は `null`。
- `default_priority`: Python クライアントのバックエンドフォールバック順。
- `note`: Cloudflare Workers は自身の送信 TLS ClientHello を変更できません。ローカル Python クライアントの `create_tls_session()` でこれらのターゲットを使用してください。

## テスト

```bash
npm test
```

## 制限

- UA パーサーはカタログに含まれるブラウザ/クライアント形式を対象にしています。未知の UA は `profile` 付きでのみ文字列上書きできます。
- token / Cookie を扱う handoff API は意図的に含めていません。handoff はローカル CLI / Python API で、使い捨てアカウントと明示的な許可のもと実行してください。
- 返すのは identity / headers / properties のスナップショットです。Discord への実際のリクエストや token の検証は行いません。
- Cloudflare Workers は自身の送信 TLS fingerprint を変更できないため、API ではローカルクライアント向けの TLS 偽装ターゲット情報のみを提供します。
