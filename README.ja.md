# discord-identity

[English](README.md) | [日本語](README.ja.md)

Discord のブラウザ、Desktop（Electron / Phoenix）、モバイル（Android / iOS）の**トークン取得元クライアントに一致する一貫したヘッダー・セッションID・Gateway IDENTIFY・science テレメトリ**を生成する、独立した Python ライブラリおよび CLI です。

Discord は 2026年12月頃から、認証トークンを「そのトークンを発行したクライアントの identity」に強く結び付ける検証をサーバー側で強化しました。User-Agent、client hints、`X-Super-Properties`、Gateway IDENTIFY の `properties`、Cookie、TLS 指紋などが発行元と一致しないと、トークンが失効し、元のブラウザ/Desktop セッションまでログアウトされます。

このプロジェクトは以下の 2026年12月のトークン失効報告を受けて作成しました。

- [dolfies/discord.py-self#954 — Token invalidated when client identity doesn't match where the token came from](https://github.com/dolfies/discord.py-self/issues/954)
- [dolfies/discord.py-self#952 — Cloudflare Websocket Code 1001](https://github.com/dolfies/discord.py-self/issues/952)
- [dolfies/discord.py-self#938 — Token getting revoked (4004) right after sending a DM (post-hCaptcha)](https://github.com/dolfies/discord.py-self/discussions/938)

> **重要:** トークン文字列だけから取得元クライアントを判定することはできません。トークンを取得したクライアントに一致するプロファイルを指定してください。curl、urllib、古い User-Agent、別ブラウザ/Desktop のプロファイルで新規トークンを probe すると、本番クライアントが接続する前にトークンが失効することがあります。

## ドキュメント

- [English README](README.md)
- [公開 API ドキュメント（日本語）](worker/README.ja.md) / [English](worker/README.md)
- [検証レポート（日本語）](REPORT.ja.md) / [English](REPORT.md)

## インストール

Python 3.10 以上が必要です。リポジトリのルートで実行してください:

```bash
python3 -m pip install -e .

# 任意: TLS 指紋再現と HTTP/2 用の curl_cffi + impit
python3 -m pip install -e '.[tls]'

# 任意: 対応する TLS 偽装バックエンドをすべてインストール
python3 -m pip install -e '.[tls-all]'
```

## クイックスタート

```bash
# プロファイル一覧
python3 -m discord_identity list

# プロファイルとサンプル identity を表示
python3 -m discord_identity show chrome-windows

# REST ヘッダー、Gateway ヘッダー、IDENTIFY、OP40/OP41 を生成
python3 -m discord_identity headers chrome-windows --token "$DISCORD_TOKEN"

# トークンはデフォルトで伏せ字。必要な場合のみ --show-token
python3 -m discord_identity headers discord-phoenix-development-windows --token "$DISCORD_TOKEN" --show-token

# 最小ヘッダーでの安全なトークンチェック（X-Super-Properties なし、トークンは出力しない）
python3 -m discord_identity check --token "$DISCORD_TOKEN" --confirm-live
python3 -m discord_identity check --token "$DISCORD_TOKEN" --confirm-live --json

# REST のみの handoff（ライブ実行は --confirm-live 必須、トークンはデフォルト伏せ字）
python3 -m discord_identity handoff create chrome-windows --token "$DISCORD_TOKEN" --confirm-live
python3 -m discord_identity handoff exchange discord-desktop-stable-windows \
  --key "$HANDOFF_KEY" --handoff-token "$HANDOFF_TOKEN" --confirm-live
python3 -m discord_identity handoff flow chrome-windows discord-desktop-stable-windows \
  --token "$DISCORD_TOKEN" --confirm-live

# /app env、ログインCookie、/experiments fingerprint、apex、render metrics を取得
python3 -m discord_identity bootstrap chrome-windows

# Discord 起動・描画 /science ペイロードを生成
python3 -m discord_identity science chrome-windows \
  --analytics-token "$ANALYTICS_TOKEN" \
  --user-id "$USER_ID"

# ローカルのブラウザ/Desktop バージョンを検出（ベストエフォート）
python3 -m discord_identity detect

# テスト
python3 -m unittest discover -s tests -v
```

必要環境: ライブラリ/CLI は Python 3.10 以上。TLS 偽装は任意です。`.[tls]` で `curl_cffi>=0.17` と `impit>=0.15.4` が入り、`create_tls_session(identity, backend="auto")` は対応する profile では `impit` を優先し、非対応の場合は `curl_cffi` にフォールバックします。その他のバックエンドは `.[primp]`、`.[rnet]`、`.[wreq]`、`.[tls_client]`、またはすべてまとめて `.[tls-all]` でインストールできます。

## 機能

### 1. 一貫した Identity 生成

`Identity` が1つの完全なクライアントセッションを保持し、すべての値をそこから生成します。

- `client_launch_id`（起動ごとの UUIDv4）
- `launch_signature`
  - Web/Desktop: 12個のクライアントmod検出ビットをクリアした UUIDv4
  - Mobile app: 数値のナノ秒形式シグネチャ
- `client_heartbeat_session_id`（30分ごとにローテーション）
- `client_app_state`
- `X-Super-Properties`（コンパクトJSON、base64）
- `Sec-CH-UA`、`Sec-CH-UA-Mobile`、`Sec-CH-UA-Platform`、`Priority`（該当ブラウザのみ）
- REST ヘッダー:
  - `Accept`、`Accept-Language`、`Accept-Encoding`
  - ブラウザ/Desktop 用の `Origin`、`Referer`、`Sec-Fetch-Dest/Mode/Site`
  - `User-Agent`、`X-Discord-Locale`、`X-Discord-Timezone`
  - `X-Debug-Options: bugReporterEnabled`
  - `X-Super-Properties`
  - fingerprint 保持時は `X-Fingerprint`（実 Web クライアントと同じ）
  - installation 保持時は `X-Installation-ID`
  - ブラウザ/Desktop の REST のみ `Cookie`
  - `Authorization`、任意で `Content-Type`
- Gateway アップグレードヘッダー（Cookie は送らない）
- Gateway IDENTIFY:
  - `capabilities`
  - `properties`（XSP + `is_fast_connect`、`gateway_connect_reasons`、任意で `installation_id`）
  - `presence`
  - `compress`
  - `client_state`
  - `qos_token`
- OP40 QoS heartbeat ペイロード（デフォルト `ver: 32`）
- OP41 time-spent ペイロード
- サーバー発行メタデータ用の `apply_experiments()`、`apply_apex_experiments()`、`apply_ready()`

### 2. プロファイルカタログ（全60プロファイル）

#### Web ブラウザ

| Family | Platforms | 備考 |
|---|---|---|
| Chrome | windows, macos, linux, android, ios | Chrome iOS は WebKit のため experimental |
| Brave | windows, macos, linux, android | UA は Chrome、`Sec-CH-UA` に `"Brave"` ブランド |
| Edge | windows, macos, linux, android | `Edg/` / `EdgA/`、`Microsoft Edge` ブランド |
| Firefox | windows, macos, linux, android, ios | Chromium client hints なし、`Alt-Used` / `TE` |
| Safari | macos, ios | Chromium client hints なし、`Priority: u=3, i` |
| Opera | windows, macos, linux | `OPR/` トークン、`Opera` ブランド |
| Vivaldi | windows, macos, linux | Chrome として振る舞う |
| Chromium | windows, macos, linux | Chromium ブランドのみ |
| Samsung Internet | android | `SamsungBrowser/` トークン、Samsung Internet ブランド |

XSP の `browser` フィールドは Discord 自身の `web.js` 検出（`eh()`）に合わせています。

- Brave desktop → `Chrome`
- Samsung Internet → `Android Chrome`
- Chrome Android → `Android Chrome`
- Edge desktop → `Edge`
- Safari iOS → `Mobile Safari`
- Firefox Android → `Android Firefox`

#### Discord Desktop

- Electron/Standard:
  - `discord-desktop-{stable,ptb,canary,development}-{windows,macos,linux}`
- Phoenix（Rust/GPUI の新クライアント）:
  - `discord-phoenix-{stable,ptb,canary,development}-{windows,macos,linux}`

エイリアス: `standard-*`、`ptb-*`、`canary-*`、`development-*`、`phoenix-*`、`desktop-stable`、`phoenix`。

#### Mobile

- `discord-android`、`discord-android-beta`、`discord-android-canary`、`discord-android-samsung`
- `discord-ios`、`discord-ipad`
- Mobile web: `chrome-android`、`safari-ios`、`samsung-internet-android`、`firefox-android`、`edge-android`

### 3. 公開メタデータプロバイダ

`providers.py` が以下の公開ソースを統合・正規化します。

- `cordapi.dolfi.es`
  - `GET /api/v2/properties/web` はサマリーを返す
  - `POST /api/v2/properties/{web|windows|mac|linux}` は完全な properties を返す
  - ウォームアップ時: `{"message":"Resource not yet loaded; try again later","retry_after":3.0}`
  - 429/5xx とウォームアップ応答をリトライ
- `api.sockets.lol`
  - `/discord/build` — `Discord`、`DiscordPTB`、`DiscordCanary` のプロパティ。Windows 用 `os_build_revision`、`os_version_is_release`、チャンネル別 native/Electron build
  - `/discord/scraped` — 公開 `GLOBAL_ENV`
  - `/browsers` — ブラウザバージョン
- Discord update manifests
  - `https://updates.discord.com/distributions/app/manifests/latest`
  - `https://updates.discord.com/distributions/phoenix/manifests/latest`
- ブラウザバージョン API
  - Chrome `versionhistory.googleapis.com`
  - Firefox `product-details.mozilla.org`
  - Edge `edgeupdates.microsoft.com`
  - Safari/Samsung/Opera は sockets.lol にフォールバック
- `discord.com/app`
  - `window.GLOBAL_ENV` を括弧バランス対応パーサで解析
  - `BUILD_NUMBER`、`VERSION_HASH`、`RELEASE_CHANNEL`、`API_VERSION`、各エンドポイント

HTTP レスポンスは gzip/deflate/zstd をデコードします。urllib 経路では、実行環境がデコードできるエンコーディングのみを広告します。

### 4. Render / 起動 bootstrap

`render.py` は実際のクライアント起動フローをモデル化します。

1. バージョン/ビルドを更新
2. `/app` の `GLOBAL_ENV` を取得し、`client_build_number` / release channel を同期
3. ログイン Cookie と `/experiments` の fingerprint / installation を取得
4. `/apex/experiments?surface=2` を取得
5. `/app` が参照する JS/CSS アセットを取得し `RenderMetrics` を計測

`RenderMetrics` は `app_ui_viewed` science イベントの以下に対応します。

- total compressed / uncompressed / transfer byte sizes
- JS / CSS の compressed / uncompressed / transfer sizes
- `load_id`
- `duration_ms_since_app_opened`
- `app_hardware_acceleration_enabled`
- `screen_name`

`/app` は数百のチャンクを参照するため、CSS/JS を代表サンプル（デフォルト最大120件）取得して計測します。

### 5. Discord `/science` 起動・描画イベント

`science.py` は実際のクライアントに近い起動バッチを生成します。

1. `libdiscore_loaded`（Phoenix では省略）
2. `session_start_client`
3. `app_ui_viewed`
4. `ready_payload_received`
5. `dm_list_viewed`

各イベントには以下が含まれます。

- `client_heartbeat_session_id`、`launch_signature`、`client_app_state`
- 単調増加する `event_sequence_number`
- `client_track_timestamp`。payload 生成時に `client_send_timestamp` を付与
- Discord の `Client_UUID` レイアウトに従う24バイトの `client_uuid`
- `rendered_locale`、`accessibility_features`、`client_performance_memory`、`cpu_core_count`
- `client_rtc_state`、viewport サイズ
- user ID または fingerprint seed からの `client_uuid` 生成

`ScienceSession.submit()` は identity の REST ヘッダーを使って `/api/v9/science` に POST します。

### 6. Phoenix / Development パッケージの解析

公式パッケージをダウンロードし、ログインやトークンなしで静的解析しました。

- Phoenix Development 2.0.101991 Windows x64
  - 実行ファイル: `DiscordDevelopment.exe`（PE32+ x86-64）
  - `WebSuperProperties` / `MobileSuperProperties` のフィールド一覧
  - UA テンプレート: `Mozilla/5.0 (...) AppleWebKit/537.36 (KHTML, like Gecko) discord/<host> Chrome/152.0.7977.169 Electron/44.12.1 Safari/537.36`
  - 埋め込みデフォルト host version: `1.0.9274` / `0.0.421` / `1.0.175`（Electron フォールバック）、モバイル `360.0` / `360.7`
  - ヘッダー名: `Referer`、`Sec-Fetch-*`、`User-Agent`、`X-Super-Properties`、`Accept-Language`、`X-Discord-Locale`、`X-Debug-Options`、`X-Routing-Key`
  - Phoenix のヘッダー一覧に `Sec-CH-UA` は含まれない
  - IDENTIFY `client_state`: `highest_last_message_id`、`read_state_version`、`user_guild_settings_version`、`user_settings_version`、`private_channels_version`、`api_code_version`
  - `capabilities: 30717`
  - science イベント: `session_start_client`、`app_ui_viewed`、`ready_payload_received`、`dm_list_viewed`。`libdiscore_loaded` はなし
  - GPUI vendor パスや `libdiscord` の identity/startup/client_versions ソースパスが埋め込まれている
- Electron Development 1.0.1065 Windows x64
  - `app.asar` と `discord_desktop_core/core.asar` はブートストラッパーのみ
  - Web アプリ本体は実行時に `discord.com/app` から読み込まれる
  - `build_info.json` は version `1.0.1065`
  - Web クライアント JS から確認:
    - 保持している `X-Fingerprint` を認証済み REST にも送信
    - `/experiments` に `X-Context-Properties: base64({"location":"Login"})`
    - QoS heartbeat は `ver: 32`
    - 起動 science の順序は上記の通り
    - `X-Routing-Key`、`X-Discord-TC`、`X-Failed-Requests` の扱い

### 7. REST のみの handoff（`/auth/handoff` → `/auth/handoff/exchange`）

`handoff.py` は REST のみで認証状態を別クライアントへ渡す 2 段階の handoff を実装します。

- `POST /api/v9/auth/handoff`（source identity）: `Authorization` 必須、body `{"key": "<UUID>"}`、応答 `{"handoff_token": "..."}`。
- `POST /api/v9/auth/handoff/exchange`（target identity）: 未認証。`Authorization` を付けず、`Content-Type: application/json` と body `{"key": "...", "handoff_token": "..."}` を送信。応答は `{"token": "...", "user": {...}}`。
- handoff token は single-use で、作成元と同一 IP からのみ exchange 可能（Userdoccers）。
- exchange 応答の `Set-Cookie`（`__dcfduid` / `__sdcfduid`）を target `Identity.cookies` にマージします。エラー応答でも Cookie が設定されます。
- 未認証で確認した API 契約:
  - 不正/欠落フィールド: `400` / code `50035`（`TOKEN_INVALID`、`BASE_TYPE_REQUIRED`）
  - `Content-Type: application/json` なし: `400` / code `50035`（`CONTENT_TYPE_INVALID`）
  - create を未認証または不正 `Authorization` で実行: `401` / code `0`
  - exchange は `Authorization` ヘッダーを無視
- 関数: `create_handoff_token()`、`exchange_handoff_token()`、`handoff_identity()`、`HandoffError`、`HandoffToken`、`HandoffResult`。
- CLI: `handoff create|exchange|flow`。ライブ実行は `--confirm-live` 必須、トークン/handoff token はデフォルトで伏せ字（`--show-token` で表示）。
- 実トークンで確認した結果（2026-12-21、Chrome 142 Windows UA で取得された検証用トークン。トークンは保存/出力せず）:
  - source は Chrome 142 Windows の完全一致 identity（UA、`Sec-CH-UA` 142、`tls_impersonate="chrome142"`）。
  - `Chrome 142 → Chrome 142` の REST-only handoff は成功し、交換後 token の REST は 200、source token も 200。
  - `Chrome 142 → Desktop`（`discord-desktop-stable-windows`）の REST-only handoff は成功。交換後の Desktop token は Gateway READY（HELLO op10 heartbeat 41250、READY で user/analytics/session フィールドを確認）し、REST は +20秒/+40秒とも 200。source token も +20秒/+40秒とも 200。`/auth/sessions` には新しい `Discord Client` セッションが追加されました。
  - 同じ token から `Chrome 142 → Desktop → Firefox → Edge → iPhone → Android` の連鎖 REST-only handoff も全ホップ成功。各交換後 token の `/users/@me` は 200、6つの token すべてが +20秒後も REST 200、`/auth/sessions` には Firefox / Edge / Discord iOS / Discord Android のセッションが追加されました。
- 未検証/注意: 40秒を超える長期安定性（連鎖 token は +20秒まで確認）、他ブラウザ/バージョン/チャンネル、exchange の正確なヘッダー/Cookie/fingerprint/TLS 要件（今回は完全一致の Chrome 142 / Desktop / Firefox / Edge / iOS / Android profile を使用）、各連鎖ホップの Gateway READY（Gateway 確認は Desktop ホップのみ）、再利用・誤 key・IP 不一致・期限切れの挙動、source/target が別 IP の場合。結果は確認した profile ペアに対するもので、普遍的な保証ではありません。
- カスタムバージョンの注意: `get_profile(..., browser_version=..., browser_major=...)` は対応する `client_hints` と `tls_impersonate` を自動再計算します。`client_hints` / `tls_impersonate` を明示した場合はその値が優先されるため、選択したバージョンと一致させてください。

### 8. Cloudflare Workers API（`worker/`）

`api.sockets.lol` / `cordapi.dolfi.es` のように使える、**API キー不要・Discord token 不要**の公開 API を `worker/` に実装しました。ドキュメント/ランディングページは `https://mee.bar/`、API ベース URL は `https://mee.bar/api` です。

- エンドポイント:
  - `GET /` — ランディング/ドキュメントページ
  - `GET /api` — API 情報とエンドポイント一覧
  - `GET /api/v1/health`
  - `GET /api/v1/platforms` / `GET /api/v1/platforms/:platform` — OS 一覧と OS 別 profile 一覧（`windows`、`macos`、`linux`、`android`、`ios`。`mac`/`osx`/`darwin`/`win`/`iphone`/`ipad` などの alias 可）
  - `GET /api/v1/profiles`（`?kind=web|desktop|mobile_app`、`?platform=macos`、`?family=chrome`。`facets` を返し、不正なフィルタは `400 invalid_filter`）
  - `GET /api/v1/profiles/:profile`
  - `GET /api/v1/tls/:profile` — バックエンド別 TLS 偽装ターゲット
  - `GET|POST /api/v1/properties/:profile`（`/api/v2/properties/:profile` も同じ）
  - `GET|POST /api/v1/identity/:profile`（`/api/v1/identity` + `?profile=` / body `profile` も可）
- `properties` / `encoded` / `headers` / `gateway`（URL、upgrade headers、token を除いた IDENTIFY、OP40/OP41）を返します。
- `tls` オブジェクトでバックエンド別の偽装ターゲット（`curl_cffi`、`impit`、`primp`、`rnet`、`wreq`、`tls_client`）、推奨バックエンド/ターゲット、デフォルト優先順を返します。Cloudflare Workers は自身の送信 TLS fingerprint を変更できないため、ローカル Python の `create_tls_session()` でこれらのターゲットを使用してください。
- **任意 UA / XSP 対応**: `user_agent` を渡すと UA から profile を導出し、バージョン・client hints・TLS target を再計算します。`xsp` / `super_properties` / `xsp_b64` で XSP の任意フィールドを上書きできます（`properties` / `encoded` / headers / IDENTIFY に反映）。Brave / Vivaldi / Chromium など UA だけでは判別できないものは `profile` を明示します。
- **token / Cookie は扱いません**: `Authorization` / `Cookie` はレスポンスに含めず、query/body の `token`、`authorization`、`cookie(s)`、`access_token`、`handoff_token` などは `400` で拒否します。handoff API は公開 Worker には置いていません。
- ステートレスなので、同じセッションを継続する場合はレスポンスの `identity` フィールド（`client_launch_id`、`launch_signature`、`client_heartbeat_session_id`、`device_vendor_id`、`initialization_timestamp`）を次のリクエストに渡します。heartbeat の 30 分ローテーションは呼び出し側の責任です。
- profile カタログは Python 版の 60 profile を `src/profiles.js` に export しています。カタログ変更後は `cd worker && npm run export` で再生成します。全 5 プラットフォーム（Windows 15、macOS 16、Linux 15、Android 9、iOS 5）に対応し、ランディングページには OS 別 profile ブラウザと OS 別サンプルがあります。
- 検証: `cd worker && npm test` で **89 tests**（全60 profile の Python パリティ + 全60 profile の UA round-trip + API/platform/UA/XSP/TLS テスト）。
- 詳細・レスポンス例・制限は `worker/README.ja.md`、検証の詳細レポートは [REPORT.ja.md](REPORT.ja.md) を参照してください。

### 9. 安全なトークンチェッカー（`check` / `check_token()`）

`check_token()` は、トークンを失効させずに生存確認できた最小ヘッダーセット（`Authorization`、`Accept`、`Accept-Language`、`User-Agent`、`X-Discord-Locale`、`X-Debug-Options`、`Content-Type`）で `GET /users/@me` を1回だけ実行します。`X-Super-Properties`、Cookie、`X-Fingerprint`、client hints、`Origin`/`Referer`/`Sec-Fetch-*` は意図的に送りません。

理由: `X-Super-Properties` の `browser` フィールドが取得元と異なる probe は `200` を返した後、数秒以内にトークンを失効させます（REST は約5秒、Gateway IDENTIFY は READY 直後）。`X-Super-Properties` を送らない最小チェッカーはこのチェックを発動させません。チェッカーはトークンを出力・返却しません。

```bash
python3 -m discord_identity check --token "$DISCORD_TOKEN" --confirm-live
python3 -m discord_identity check --token "$DISCORD_TOKEN" --confirm-live --json
```

```python
from discord_identity import check_token

result = check_token(token)
print(result.status, result.ok, result.user.get("username"))
```

条件マトリクスと注意点は [REPORT.ja.md](REPORT.ja.md) のセクション11を参照してください。

### 9.1 トークン失効条件（実測）

- **確認された唯一の失効トリガー:** 存在する `X-Super-Properties.browser` 値がトークンの source browser 文字列と完全一致しない場合。大文字小文字と空白に敏感で、`""`、`"chrome"`、`"Chrome "`、`"Firefox"`、`"Discord Client"`、`null`、非文字列はすべて数秒以内に失効させます。`browser` key の欠落は無視され、壊れた XSP も無視されます。
- **安全（失効しなかった）:** UA、`Sec-CH-UA`、`browser_version`、`client_build_number`、launch ID/signature、heartbeat session ID、`browser_user_agent`、XSP `os`、IP 変更、Cookie、fingerprint、installation ID、timezone、locale、fetch metadata、debug/context/routing header、content-type/accept/accept-encoding、auth scheme variant、重複 JSON key（最後が有効で、最終的な `browser` 値のみが重要）。XSP なしの最小 header はどの UA でも安全です。
- **バインドは UA ではなく XSP `browser`:** Firefox UA + XSP `browser="Chrome"` の handoff token は生存し、`/auth/sessions` は `platform=Chrome` と記録しました。XSP `browser` だけを `"Firefox"` に変えると +5秒で失効しました。coherence と anti-abuse の安全性のため、完全な profile を一致させることを引き続き推奨します。
- **Gateway IDENTIFY:** `properties.browser` のみが重要です。`properties={}` や `{"browser":"Chrome"}` は READY で生存、`properties` 欠落は op9 INVALID_SESSION だが生存、その他の IDENTIFY field と upgrade header はトークン生存には必須ではありません。
- **Handoff:** create は source token でも最小 header でも動作し、exchange は target の XSP `browser` に紐づいたトークンを発行し、`/auth/sessions` に target の OS/platform を記録します。Handoff token は single-use、IP bound、短命（15秒/33秒で `TOKEN_EXPIRED` を観測。exchange 直前に新規作成）で、exchange は Discord の shared resource により rate limit（`429` code `40062`）されます。検証済み target: Chrome 131 Windows、Firefox macOS、Safari macOS、Desktop Windows、Android、Phoenix stable/development Windows、Desktop macOS、Edge Windows、Chrome Android、Discord iOS、Brave Windows、Opera Windows、Samsung Internet Android、Firefox Android、Safari iOS（加えて以前の Chrome 142 Desktop/Firefox/Edge/iPhone/Android chain）。
- **Remote auth:** handshake と `pending_ticket` は動作しますが、`POST /users/@me/remote-auth/finish` は Android handoff token でもアカウントのパスワード（`401` code `60003`）を要求しました。パスワードを使うと `POST /mfa/finish`（`mfa_type: "password"`）と `X-Discord-MFA-Authorization` 付きの `remote-auth/finish` は成功（`204`）しますが、最後の `POST /users/@me/remote-auth/login` は Desktop/Chrome の両 identity、MFA cookie/header の有無にかかわらず `400 captcha-required`（hCaptcha）を返します。NoneCap（`hcaptcha`/`hcaptcha_enterprise`）は live challenge を解き `P1_` token、solver UA、`resp_key` を返しましたが、Discord は拒否しました：solver UA != client UA → `400` 新しい captcha（その retry では ticket 有効）、solver UA == client UA → `404` code `20042` `Invalid remote authentication ticket`（ticket 無効化）。MFA path を完了した flow では最初の captcha retry まで ticket が有効でしたが、`finish` が MFA challenge なしで `204` を返した flow では retry が `404` になりました。Ticket は remote-auth WebSocket/desktop 側の IP にバインドされ、login だけを proxy すると `404`、両方を proxy すると有効なままでした。NoneCap の enterprise solve は安定した proxy exit IP が必要で、共有 residential proxy/tunnel でも `400`/`404` になりました。Cancel は動作します（`204`）。
- **One-time login:** email の forgot-password ticket が必要で、不正 ticket は `400` code `20049` を返します。
- **Logout:** `POST /auth/logout` は使用したトークンのみを失効させます。`POST /auth/sessions/logout` はアカウントのパスワード（`60003`）が必要です。MFA elevation（`/mfa/finish` + `X-Discord-MFA-Authorization`）付きで実 handoff session hash を送ると `204` を返し、その session の token のみを失効させます（source は `200` のまま、dummy hash は `500`）。

完全なマトリクス、target、制限は [REPORT.ja.md](REPORT.ja.md) セクション12を参照してください。

## TLS 偽装バックエンド

`create_tls_session(identity, backend="auto")` は、profile に合った TLS/HTTP2 フィンガープリントの requests 風セッションを返します。`auto` は対応する profile で `impit` を優先し、次に `curl_cffi`、`wreq`、`primp`、`rnet`、`tls_client` の順にフォールバックします。

| バックエンド | extra | 備考 |
|---|---|---|
| `curl_cffi` | `.[tls]` | デフォルトのフォールバック。Chrome / Firefox / Safari / Android / iOS / Desktop を最も広くカバー。 |
| `impit` | `.[tls]` / `.[impit]` | Apify の Rust 製偽装クライアント。対応する Chrome / Firefox デスクトップと iOS Web profile で `auto` が優先。HTTP/3 対応。 |
| `primp` | `.[primp]` | Rust 製。Chrome / Edge / Firefox / Safari / Opera profile と OS 上書きに対応。 |
| `rnet` | `.[rnet]` | Rust 製。Chrome / Edge / Firefox / Safari / Opera / OkHttp profile（やや古いバージョン群）。 |
| `wreq` | `.[wreq]` | Rust 製。高忠実度の Chrome / Edge / Firefox / Safari / Opera / OkHttp profile。 |
| `tls_client` | `.[tls_client]` | Go uTLS ベース。Chrome / Brave / Firefox / Safari / Opera / OkHttp identifier。 |

```python
from discord_identity import create_tls_session, resolve_tls_backend

backend = resolve_tls_backend(identity, "auto")
session = create_tls_session(identity, backend="auto")
# 特定のエンジンを強制する場合:
session = create_tls_session(identity, backend="impit")
```

CLI では `session`、`handoff`、`seed`、`bootstrap`、`science` で `--tls-backend {auto,curl_cffi,impit,primp,rnet,wreq,tls_client}` を指定できます。handoff、identity seeding、`/apex/experiments`、`/science` 送信、`/app` bootstrap は選択したバックエンドを使い、`auto` の場合のみ利用不可時に urllib へフォールバックします。

> **どんな偽装クライアントも検知ゼロを保証できません。** TLS/JA3/JA4 は検知材料の一部にすぎません。UA、client hints、`X-Super-Properties`、Cookie、Gateway IDENTIFY、IP、リクエスト挙動を一貫させ、profile と異なるバックエンド target や identity を混在させないでください。

## Python API

```python
from discord_identity import (
    Identity,
    get_profile,
    bootstrap_identity,
    ScienceSession,
    RenderMetrics,
    create_tls_session,
)

identity = Identity(
    get_profile("chrome-windows"),
    locale="ja",
    timezone="Asia/Tokyo",
    cookies="__dcfduid=...; __sdcfduid=...",
    fingerprint="...",
    installation_id="...",
)

headers = identity.rest_headers(token, json_body=True)
gateway_headers = identity.gateway_connect_headers()
gateway_url = identity.gateway_url()
identify = identity.gateway_identify(token)

# TLS 偽装セッション（auto: impit が利用可能なら impit、なければ curl_cffi）
session = create_tls_session(identity)

# ライブ bootstrap
result = bootstrap_identity("chrome-windows")
print(result.environment.build_number)
print(result.render_metrics.total_compressed_byte_size)

# Science 起動 payload
science = ScienceSession(
    result.identity,
    analytics_token="...",
    user_id="...",
)
science.startup_events(result.render_metrics)
payload = science.payload()
```

### READY メタデータ

最近の `/experiments` は `installation` を返さない場合があります。Gateway READY 受信後に以下で保存してください。

```python
identity.apply_ready(ready_payload)
```

保存される値:

- `analytics_token`
- `user.id`
- `session_id`
- `apex_experiments.installation` / `installation`

`ScienceSession` は保存済みの analytics token と user ID を自動的に使用します。

### Handoff

```python
from discord_identity import Identity, get_profile, handoff_identity

source = Identity(get_profile("chrome-windows"), cookies="...", fingerprint="...")
target = Identity(get_profile("discord-desktop-stable-windows"))
result = handoff_identity(source, target, token)
print(result.user, bool(result.cookies))
```

`handoff_identity()` は source で `/auth/handoff` を作成し、target の identity で `/auth/handoff/exchange` を実行します。実トークンを使うライブ検証は、使い捨てアカウントで明示的に許可された場合のみ行ってください。既存 profile のブラウザバージョンを上書きする場合、`get_profile()` は対応する `client_hints` と `tls_impersonate` を自動再計算します（明示指定した値は優先されます）。

### 安全なトークンチェック

```python
from discord_identity import check_token, checker_headers

headers = checker_headers(token)
result = check_token(token)
print(result.status, result.ok, result.user.get("username"))
```

`checker_headers()` は `Authorization`、`Accept`、`Accept-Language`、`User-Agent`、`X-Discord-Locale`、`X-Debug-Options`、`Content-Type` のみを返します。`X-Super-Properties` を含まないため、XSP `browser` 不一致による失効を発動しません。`check_token()` は `TokenCheckResult` を返し、トークンを保存・出力しません。

## 安定性ルールと既知の罠

1. **取得元に一致するプロファイルを使う。**
   - Chrome トークン → `chrome-*`
   - Brave トークン → `brave-*`
   - Edge トークン → `edge-*`
   - Firefox トークン → `firefox-*`
   - Safari トークン → `safari-*`
   - Discord Desktop トークン → `discord-desktop-*`
   - Phoenix トークン → `discord-phoenix-*`
   - Android app トークン → `discord-android*`
   - iOS app トークン → `discord-ios*`
2. **新規トークンを別クライアントの完全な identity で probe しない。** `X-Super-Properties` の `browser` フィールドが取得元と異なる（空文字列を含む）と、probe 自体は `200` を返しても数秒以内にトークンが失効します。`X-Super-Properties` を送らない最小チェッカー（`check_token()`）では失効せず、UA・client hints・browser version・build number・launch signature・XSP `os` の単独不一致でも失効しませんでした。XSP `browser` の不一致は絶対に送らないでください。
3. **Desktop トークンと Web identity を混ぜない。**
4. **Mobile のバージョンコードは重要。**
   - Android UA と `client_build_number` は versionCode（例: `316011`）に一致させる
   - iOS UA の build number と `client_build_number` を一致させる
5. **Phoenix は検証済みだが experimental。**
   - UA、XSP フィールド順、client_state、capabilities は 2.0.101991 バイナリから検証済み
   - 実行時の host version や installation 固有値は上書きが必要な場合がある
6. **TLS/HTTP2 も重要。**
   - `create_tls_session(identity, backend="auto")`（または特定のバックエンド）と `identity.profile.tls_impersonate` を使う
   - ヘッダーが完璧でも標準 Python TLS + Chrome/Brave UA は検出される可能性がある
7. **Heartbeat ローテーション。**
   - 30分ごとに `identity.rotate_heartbeat_if_needed()` を呼ぶ、またはヘッダーを再生成する
8. **バージョン更新。**
   - 長時間運用では `refresh_profile()` と `fetch_identity_seed()` を定期実行する
9. **ヘッダーエンコーディング。**
   - urllib は自動解凍しない。本ライブラリは gzip/deflate/zstd を処理し、デコード可能なエンコーディングのみ広告する
10. **レート制限。**
    - `request_json()` は 429 の `retry_after` / `Retry-After` を尊重し、ウォームアップ/5xx もリトライする
11. **CLI のトークン保護。**
    - `headers` は `Authorization` と IDENTIFY token をデフォルトで伏せ字にする
    - `science` は analytics token をデフォルトで伏せ字にする
    - `check` はトークンを出力しない
12. **デフォルトで認証テストを実行しない。**
    - 明示的に依頼され、範囲を限定された場合以外、実トークンテストを実行しない
13. **安全な検証には最小チェッカーを使う。**
    - `check_token()` / `check` は `X-Super-Properties`、Cookie、fingerprint、client hints、browser fetch metadata を送らない
    - 完全な identity で probe する場合は取得元と完全一致させる。XSP `browser` の不一致が確認済みの失効トリガー

## 関連する GitHub issue とエラー報告

| Issue / PR | 関連内容 |
|---|---|
| [discord.py-self#954](https://github.com/dolfies/discord.py-self/issues/954) | 核心報告: 発行元クライアントと identity が不一致だとトークンが失効。Brave/Chrome/Firefox/Desktop の不一致検証、probe 警告、必要な UA/Sec-CH-UA/XSP/Cookie/Gateway/IDENTIFY、OP40/OP41。 |
| [discord.py-self#952](https://github.com/dolfies/discord.py-self/issues/952) | `1001 → 4003 → 4004 → 401` の Cloudflare WebSocket / セッション失効報告。 |
| [discord.py-self#938](https://github.com/dolfies/discord.py-self/discussions/938) | hCaptcha 後の 4004 に関する以前の議論。公開 CAPTCHA solver の品質について maintainer コメント。 |
| [discord.py-self#951](https://github.com/dolfies/discord.py-self/issues/951) | 新しい TLS fingerprint / fingerprinting 議論。 |
| [discord.py-self#766](https://github.com/dolfies/discord.py-self/issues/766) | cordapi.dolfi.es 障害とフォールバックの脆弱性。 |
| [discord.py-self#500](https://github.com/dolfies/discord.py-self/issues/500) | 過去の TLS fingerprinting issue。 |
| [Copycord commit ba5a41b](https://github.com/Copycord/Copycord/commit/ba5a41bcbdcb4304b5dab48d23b14ae27ee33586) | 実 Web クライアントに合わせる: IDENTIFY capabilities `1767421`、コンパクト JSON、READY timing、curl_cffi 0.17.1。 |
| [RustCord PR #320](https://github.com/VRonGitHub/RustCord/pull/320) | 最初の API リクエスト後に新規ログインが死ぬ問題。BoringSSL/wreq による TLS/HTTP2 fingerprint。 |
| [RustCord PR #194](https://github.com/VRonGitHub/RustCord/pull/194) | ログインセッション終了、言語/タイムゾーン、invalid-session 処理。 |
| [RustCord #153](https://github.com/VRonGitHub/RustCord/issues/153) | 401 unauthorized / client identity の差異。 |
| [discord-userdoccers #627](https://github.com/discord-userdoccers/discord-userdoccers/issues/627) | QoS token / OP40/OP41 調査。 |
| [discord-userdoccers #629](https://github.com/discord-userdoccers/discord-userdoccers/pull/629) | QoS token protobuf ドキュメント。 |
| [discord-api-docs #8339](https://github.com/discord/discord-api-docs/issues/8339) | update manifest の Linux platform 扱い。 |
| [discord-api-docs #5890](https://github.com/discord/discord-api-docs/issues/5890) | Samsung Galaxy Store `samsungRelease` クライアントの非推奨。 |
| [Discord Userdoccers Reference](https://docs.discord.foundation/reference) | Client properties、launch signature、mobile 例、release channel。 |
| [Discord Userdoccers Authentication](https://docs.discord.foundation/authentication) | Fingerprint、セッション、session client info。 |
| [Discord Userdoccers Experiments](https://docs.discord.foundation/topics/experiments) | Fingerprint、installation、Apex experiments。 |
| [Discord Userdoccers CAPTCHA](https://docs.discord.foundation/topics/captcha-handling) | CAPTCHA ヘッダー、hCaptcha Enterprise フィールド。 |
| [ListeningKit systems map](https://log.listeningkit.com/docs/howItWorks/platforms/discord/systems) | 起動/IDENTIFY/OP40/OP41/セッション挙動のキャプチャ。 |
| [project-phoenix anti-abuse parity](https://github.com/RoxasYTB/project-phoenix/blob/main/docs/ANTI_ABUSE_PARITY.md) | 非公式の parity メモ。ヘッダー順、Cookie、WebSocket handshake、experiments context。 |
| [Probabilities/Discord-Api](https://github.com/Probabilities/Discord-Api) | sockets.lol エンドポイント文書（サーバーコードは非公開）。 |
| [Clypus/phoenix-selfbot](https://github.com/Clypus/phoenix-selfbot) | Phoenix/Desktop 抽出 identity の参考。バイナリと照合。 |
| [Vendicated/DiscordPhoenixPatcher](https://github.com/Vendicated/DiscordPhoenixPatcher) | Phoenix 配布/manifest/パッチ詳細。 |
| [sunbird-tools/sunbird](https://github.com/sunbird-tools/sunbird) | Phoenix バイナリ/ソースパス/host メタデータ調査。 |
| [Masterain98/discord-quest-helper](https://github.com/Masterain98/discord-quest-helper) | Desktop super-properties の CDP/フォールバック調査。 |
| [sparklost/endcord](https://github.com/sparklost/endcord) | Desktop client properties 参考。 |

### 追加で参照した報告

- RustCord PR #320 が参照する報告: [#37](https://github.com/VRonGitHub/RustCord/issues/37)、[#75](https://github.com/VRonGitHub/RustCord/issues/75)、[#84](https://github.com/VRonGitHub/RustCord/issues/84)、[#86](https://github.com/VRonGitHub/RustCord/issues/86)、[#90](https://github.com/VRonGitHub/RustCord/issues/90)、[#153](https://github.com/VRonGitHub/RustCord/issues/153)、[#283](https://github.com/VRonGitHub/RustCord/issues/283)、[#284](https://github.com/VRonGitHub/RustCord/issues/284)、[#301](https://github.com/VRonGitHub/RustCord/issues/301)、[#307](https://github.com/VRonGitHub/RustCord/issues/307) — 新規ログインが 4004/401 で死ぬ、または最初の API リクエスト後に死ぬ報告。
- [Copycord PR #248 / commit ba5a41b](https://github.com/Copycord/Copycord/commit/ba5a41bcbdcb4304b5dab48d23b14ae27ee33586) — IDENTIFY capabilities、コンパクト JSON、READY timing、curl_cffi 更新。
- [Copycord PR #249](https://github.com/Copycord/Copycord/pull/249) — トークンリクエストを Chrome 偽装 HTTP クライアント/プロキシへ移行。
- [discord.py-self #954 comments](https://github.com/dolfies/discord.py-self/issues/954) — aamiaa の API テスト（XSP `browser` 変更、または XSP `os` + IP 同時変更で失効。UA/Sec-CH-UA/Cookie/launch signature/session/build/browser version の変更単独ではその API テストでは失効しなかった）、assert34 の identity matching / one-time login / JS query 提案、トークンを発行したブラウザ/アプリをログアウトしないよう警告。
- [discord.py-self #939](https://github.com/dolfies/discord.py-self/pull/939) — Desktop identity 調査で参照した info API timeout/fallback 関連。

### エラーシグネチャ

| Signal | 意味 |
|---|---|
| WS close `1001` | Cloudflare が WebSocket を切断（TLS/HTTP2/ヘッダー不一致）。 |
| WS close `4003` | セッション無効化。 |
| WS close `4004` | 認証失敗 / トークン拒否。終端。再接続しない。 |
| REST `401` | トークン失効。発行元セッションもログアウトしている場合がある。 |
| REST `429` + `retry_after` | 指定時間待機し、同じリクエストを再送。 |
| cordapi ウォームアップ | `{"message":"Resource not yet loaded; try again later","retry_after":3.0}` — 待機してリトライ。 |
| 圧縮本文の `UnicodeDecodeError` | urllib が gzip/deflate/zstd を解凍せず返した。`decode_body()` / `read_urllib_body()` で修正済み。 |
| Safari の cordapi UA 文字化け | 上流プロバイダの不具合。cordapi の Safari UA を信用せず、自前 UA / sockets を使用。 |
| `/experiments` に `installation` がない | サーバー挙動変更。`/apex/experiments` と `apply_ready()` を使用。 |
| `browser=brave` Validation Error | cordapi 未対応。Brave プロファイルをローカル構築し、Chrome バージョン + Brave ブランドを使用。 |
| `browser=edge` ウォームアップ | cordapi の遅延ロード。`request_json` でリトライ、または edgeupdates/sockets から Edge を構築。 |

## 検証結果

単体テストと公開 bootstrap 検証では Discord のユーザートークンを使用していません。以下の handoff E2E 検証は、使い捨ての検証用トークンのみを使用しています。

- `python3 -m unittest discover -s tests -v`: **70 tests passed**
- `cd worker && npm test`: **89 tests passed**（全60 profile の Python パリティ + UA round-trip + API/UA/XSP/TLS テスト）
- 9トークン Chrome 142 マトリクス（全トークン同一 UA）: 9件中8件が生存、生存8アカウントすべてで same-profile / 5ホップ連鎖 handoff 成功、source Gateway READY 8/8。Edge / Android ターゲットの Gateway `op9` と `/auth/handoff/exchange` の `429`（`retry_after` 約3595.758秒）は [REPORT.ja.md](REPORT.ja.md) に記載。
- レート制限解除後の追検証（同じ Chrome 142 トークン）: T1〜T9 すべて REST 200、Edge / Android への新規直接 handoff は両方とも Gateway READY、Edge / Android の target / source は +20秒/+60秒とも REST 200、handoff token 再利用は `400 TOKEN_INVALID` ではなく `429`（`retry_after` 1.451秒、その後 3596.615秒）。
- `https://mee.bar/api` の任意 UA / XSP 実 API 検証: **981 チェック、失敗 0**（60 profile 明示、27 派生、10 カスタム UA、XSP 上書き、token/Cookie 拒否）。
- TLS バックエンド検証: `curl_cffi`、`impit`、`primp`、`rnet`、`wreq`、`tls_client` すべてが HTTP/2 リクエストに成功。Chrome 142 は全バックエンドで JA4 `t13d1516h2_8daaf6152771_d8a2da3f94cd` に一致。`impit` での `bootstrap_identity()` も成功。
- Chrome バージョン差検証（2026-12-21）: Chrome 142 token を Chrome 143/149 identity で使用したケースと、handoff で作成した Chrome 148 token を Chrome 149 identity で使用したケースはすべて REST 200 / Gateway READY。exact source/target identity も +10秒後まで REST 200。同じマトリクスを `impit` TLS 偽装でも再検証し、同結果でした（Chrome 148/149 は `impit` では `chrome142` に対応）。詳細は [REPORT.ja.md](REPORT.ja.md)。
- トークン失効条件検証（2026-12-23）: Chrome 159 macOS token は `X-Super-Properties` なしの最小 Chrome 131 Windows チェッカーで生存。handoff token を使った対照実験では XSP `browser` の不一致（`""` を含む）が数秒以内に失効させ（REST は 200 を返した後、Gateway IDENTIFY は READY を返した直後）、UA/client hints/version/build/launch signature/XSP `os`/IP 単独の不一致では失効しませんでした。詳細は [REPORT.ja.md](REPORT.ja.md) セクション11。
- 失効条件・回避策の網羅検証（2026-12-23/24）: XSP `browser` の完全一致ルールを Chrome/Firefox/Safari/Desktop/Phoenix/Edge/Brave/Opera/Samsung Internet/Android/iOS handoff token で確認（大文字小文字/空白/非文字列/null/空文字は失効、欠落/壊れた XSP は無視、重複 key は最後が有効）。最小 header は20以上の UA で生存。Gateway IDENTIFY は `properties.browser` のみをチェック。REST endpoint/header/auth variant は生存。Handoff target の Chrome 131 Windows、Firefox macOS、Safari macOS、Desktop Windows、Android、Phoenix stable/development Windows、Desktop macOS、Edge Windows、Chrome Android、Discord iOS、Brave Windows、Opera Windows、Samsung Internet Android、Firefox Android、Safari iOS を REST + Gateway READY + session `client_info` で検証。Firefox UA + XSP `browser="Chrome"` のハイブリッドは生存し `platform=Chrome` と記録され、バインドが UA ではなく XSP `browser` であることを確認。Handoff token は single-use、IP bound、短命（15秒/33秒で `TOKEN_EXPIRED` を観測）、exchange は shared resource rate limit（`40062`）。Remote auth finish は Android handoff token でもアカウントのパスワード（`60003`）が必要。パスワードを使うと `/mfa/finish` と `remote-auth/finish` は成功（204）するが、最後の `remote-auth/login` は hCaptcha（`400 captcha-required`）でブロックされる。NoneCap で challenge は解けたが Discord は token を拒否（solver UA 不一致 → `400` 新しい captcha、solver UA 一致 → `404` `20042` invalid ticket）。One-time login は email ticket が必要（`20049`）。`POST /auth/logout` はそのトークンのみを失効。`POST /auth/sessions/logout` はパスワードが必要で、実 handoff session hash では `204` を返し source は `200` のまま。詳細は [REPORT.ja.md](REPORT.ja.md) セクション12。
- `cordapi.dolfi.es` GET/POST: build 698700、完全な properties を取得
- `api.sockets.lol/discord/build`、`/discord/scraped`、`/browsers`: 成功
- Web bootstrap:
  - `/app` env: build `698700`、hash `9e6c9ddb6c77fee094f9c05eacd8ee93b2e03a8c`
  - Cookie + fingerprint: 成功
  - render metrics: 120 assets、compressed 5,015,045 bytes / uncompressed 18,472,419 bytes
  - science startup: 5 events
  - Gateway HELLO（op 10、heartbeat interval 41250）: IDENTIFY/トークンなしで成功
- Phoenix Development:
  - version `2.0.101991`
  - 検証済み UA / XSP / capabilities 30717 / client_state
  - Cookie + fingerprint: 成功
  - science startup: 4 events（`libdiscore_loaded` なし）
- Electron Development:
  - version `1.0.1065`、Electron `44.13.2`、native `101988`、build `698700`
  - Cookie + fingerprint: 成功
- Handoff 未認証プローブ（2026-12-21、トークンなし）:
  - `/auth/handoff/exchange`: 不正 token → `400`/`50035` `TOKEN_INVALID`、欠落 → `BASE_TYPE_REQUIRED`、Content-Type なし → `CONTENT_TYPE_INVALID`
  - `/auth/handoff`: 未認証/不正 `Authorization` → `401`/`0`
  - exchange 応答はエラー時も `__dcfduid` / `__sdcfduid` Cookie を設定。exchange は不正な `Authorization` を無視
- Handoff 認証付き E2E（2026-12-21、検証用の Chrome 142 token。トークンは保存/出力せず）:
  - Chrome 142 source identity（UA、`Sec-CH-UA` 142、`tls_impersonate="chrome142"`）で `/users/@me` 200
  - `Chrome 142 → Chrome 142` handoff: create/exchange 成功、交換後 token REST 200、source token REST 200
  - `Chrome 142 → Desktop` handoff: create/exchange 成功、Desktop token REST 200、Gateway READY（op10 heartbeat 41250）、+20秒/+40秒で Desktop/source とも REST 200
  - 連鎖 `Chrome 142 → Desktop → Firefox → Edge → iPhone → Android`: 全ホップ create/exchange 成功、各新 token REST 200、6 token すべて +20秒後も REST 200
  - `/auth/sessions` に新しい `Discord Client`、Firefox、Edge、Discord iOS、Discord Android セッションを確認

一般の認証付き E2E（実トークンでのログイン、IDENTIFY、認証済み REST）は、この handoff 検証以外は**未実施**です。認証情報の探索も行っていません。

## 未検証の仮説と今後の調査

以下は**未確認の可能性**であり、検証済みの動作ではありません。動作する修正として扱わず、重要なトークンで試さないでください。

- **Chrome → Desktop の handoff:** 2026-12-21 に Chrome 142 Windows の token から `discord-desktop-stable-windows` への REST-only handoff を実トークンで確認しました。Chrome 142 の完全一致 identity で create し、Desktop identity で exchange すると、新しい Desktop token は REST 200 かつ Gateway READY、source token は +40秒後も 200、`/auth/sessions` には新しい `Discord Client` セッションが追加されました。続けて `Chrome 142 → Desktop → Firefox → Edge → iPhone → Android` の連鎖 handoff も全ホップ成功し、6 token すべてが +20秒後も REST 200、`/auth/sessions` には Firefox / Edge / Discord iOS / Discord Android のセッションが追加されました。これは以前の「Chrome 由来 handoff token は失効する」という観察と異なりますが、当時は UA/client hints/XSP/TLS の不一致が原因だった可能性があります。確認したのは1つの token/アカウントのみなので、普遍的な保証として扱わないでください。他の組み合わせでは使い捨てアカウント/トークンを使い、handoff 作成時は取得元クライアントの正確なヘッダーを維持し、Gateway READY と認証済み REST の両方がソースセッションを失効させずに成功するまで安定した手段とみなさないでください。
- **Desktop チャンネル identity の鮮度:** 長時間セッションで `os_version`、`os_build_revision`、`native_build_number`、`browser_version` の小さな差異を Discord が許容するかは完全には解明されていません。本ライブラリは保守的に全項目を更新・一致させています。
- **`X-Routing-Key` / `X-Discord-TC`:** クライアントコードで観測された任意ヘッダーですが、現在デフォルトでは生成していません。サーバー側での重要性は不明です。
- **Phoenix の実行時値:** 実行時の host version や installation 固有値は、バイナリ/manifest の静的デフォルトと異なる場合があります。可能なら実 Phoenix セッションから取得してください。
- **認証付き E2E:** 2026-12-21 の handoff 検証（検証用 Chrome 142 token）以外、実トークンでのログイン、IDENTIFY、認証済み REST はこのプロジェクトでは未実施です。トークンは保存していません。

## 既知の制限

- `cordapi.dolfi.es` のサーバーソースは非公開。挙動は実 GET/POST レスポンスと `discord.py-self` の利用コードから解析。
- `api.sockets.lol` のサーバーソースは非公開。公開 `Probabilities/Discord-Api` リポジトリにはドキュメントのみ。
- cordapi と sockets.lol は一時的にバージョン/ビルドが食い違うことがある。Desktop refresh は cordapi + manifest + sockets を統合し、現在の stable データを優先。
- Phoenix の実行時 host version や installation 固有値は manifest/静的デフォルトと異なる場合がある。必要なら実機キャプチャから上書き。
- Mobile app の version/build デフォルトは一例。実トークンでは取得元の正確な version/build/device を指定する。
- `/experiments` は現在 `installation` を返さない場合がある。`/apex/experiments` と READY metadata を使用。
- cordapi の Safari Web properties は文字化けする場合がある。sockets `/browsers` / ローカル検出を使い、バージョンを上書きする。
- `fetch_render_metrics()` は `/app` の全チャンクではなく代表サブセットを計測する。
- handoff は Chrome 142 → Desktop の1ペアで実トークン検証済み（REST 200、Gateway READY、+40秒の source session 維持）。他ブラウザ/バージョン/チャンネル、長期安定性、IP 不一致などは未検証。`handoff` CLI は誤操作防止のため `--confirm-live` 必須。
- `client_hints` / `tls_impersonate` を明示上書きした場合はその値が使われる。選択したブラウザバージョンと一致させてください。
- このライブラリはログインやトークン抽出を自動化しない。一貫したクライアント identity / ヘッダー / テレメトリデータのみを生成する。

## 開発

```bash
python3 -m compileall -q .
python3 -m unittest discover -s tests -v
```

プロジェクト構成:

```text
discord_identity/
├── __init__.py
├── models.py        Profile / locale helpers
├── properties.py    XSP / Sec-CH-UA / launch_signature / GREASE
├── catalog.py       profile catalog and fallback versions
├── identity.py      Identity (REST / Gateway / IDENTIFY / session rotation)
├── fetch.py         info API / manifests / versions / experiments seed
├── providers.py     cordapi / sockets.lol / GLOBAL_ENV / apex / retry-aware HTTP
├── render.py        /app asset measurement and bootstrap
├── science.py       Discord startup/render /science events
├── detect.py        local browser/desktop detection
├── transport.py     TLS 偽装バックエンド（curl_cffi/impit/primp/rnet/wreq/tls_client）
├── handoff.py       REST-only /auth/handoff create/exchange, error handling, cookie capture
└── cli.py           CLI
tests/
├── test_identity.py
├── test_research.py
├── test_transport.py
└── test_handoff.py
worker/
├── src/index.js     public token-free API routes / validation / CORS
├── src/identity.js  JS Identity: REST/Gateway headers, IDENTIFY, OP40/OP41
├── src/properties.js XSP, client hints, launch signatures, locale helpers
├── src/profiles.js  generated from Python catalog
├── scripts/export_data.py  Python -> profiles.js + fixtures
├── test/            Node API tests + Python parity fixtures
├── wrangler.jsonc   Workers config
├── README.md        API documentation (English)
└── README.ja.md     API documentation (Japanese)
```

## 調査・実装の詳細履歴

ここでは、現在の実装に至るまでの調査、設計、試行錯誤、修正内容を記録します。将来読者が同じ Discord の挙動を再調査しなくて済むようにするためのセクションです。

### A. 背景

このプロジェクトは、クライアント identity がトークン発行元と一致しない場合に Discord がトークンを失効させる問題の調査から生まれました。

- Chrome 由来のトークンを Desktop ヘッダーで使うと Gateway が `4004`、REST が `401` になり、元のセッションも失効することがありました。
- REST のみの `/auth/handoff` → `/auth/handoff/exchange` を異なる identity の組み合わせで試した初期の検証では挙動が不安定でしたが、`discord.py-self` の Desktop コンテキストに合わせた Desktop トークンは安定して動作しました。
- 決定的な発見は `discord.py-self#954` でした。Discord はトークンの発行元クライアントと一致しない identity のトークンを失効させていました。

そのため identity ロジックを別クライアントに埋め込まず、独立した再利用可能なライブラリとして作られました。

### B. 設計を決めた #954 の知見

中心レポート（[#954](https://github.com/dolfies/discord.py-self/issues/954)）の内容:

- 発行元クライアントと identity が異なると、ログイン直後にトークンが失効する。
- `1001 → 4003 → 4004`、その後 `/users/@me` が `401` になる。
- 2026年12月18〜19日の新規トークン検証:
  - Brave 159 トークン + Chrome 160 identity → 数秒で失効、Brave セッションもログアウト。
  - Discord Desktop 1.0.9275（Electron 44.13.2、Chromium 152.0.7977.169、native 101989）+ Chrome web identity → 同様。
  - Chrome 160 トークン + Chrome 160 REST/Gateway → 動作。
  - Firefox トークンを Chrome として提示 → 失効。
  - urllib/curl や古い固定 UA で新規トークンを probe するだけで、bot 接続前に失効することがある。
- 必要な identity 要素:
  - 発行元に合った User-Agent と `Sec-CH-UA`。
  - 一致する `X-Super-Properties` と Gateway IDENTIFY `properties`（`launch_signature`、30分でローテーションする `client_heartbeat_session_id`、`client_app_state`、現在の `client_build_number`）。
  - Desktop は追加で `client_version`、`native_build_number`、`os_build_revision` など。
  - ログインページの Cookie（`__dcfduid`、`__sdcfduid`）は REST のみ。Gateway には送らない。
  - Gateway アップグレードヘッダーを REST と一致させる（UA、`Sec-CH-UA`、Origin、Accept-Language、Sec-Fetch-*）。
  - IDENTIFY は `capabilities: 1767421`、`client_state`、`qos_token`、transport に合った `compress`、さらに OP40/OP41。
  - トークンを発行したブラウザ/アプリをログアウトしない。

issue コメントからの知見:

- `assert34` は設定可能な identity profile、ワンタイムログイン（`/auth/forgot` + `/auth/one-time-login`）、実クライアントの identity を取得する JS コンソールクエリを提案しました。
- `aamiaa` の API のみの実験では、XSP `browser` の変更で失効、XSP `os` と IP の同時変更で失効しましたが、UA/Sec-CH-UA/Cookie/launch signature/session/build/browser version の変更単独では失効しませんでした。API のみの結果であり、本ライブラリは Gateway を含めた安全性のため全項目を一致させます。
- 関連レポート: #952（`1001 → 4003 → 4004`）、#938（hCaptcha 後の 4004）、#951（新しい TLS fingerprint）、#766（cordapi 障害）、#500（過去の TLS fingerprinting）。
- Copycord commit `ba5a41b` が Web IDENTIFY capabilities `1767421`、コンパクト JSON、READY timing、curl_cffi 0.17.1 を確認。
- RustCord PR #320/#194 と関連報告が、最初の API リクエスト後の新規ログイン死亡、TLS/HTTP2 fingerprint、発行元 identity 不一致を文書化しました。

### C. Provider とクライアント内部の調査

#### cordapi.dolfi.es

実際の GET probe:

- `/` — 静的 HTML のみで `/static/style.css` と `/static/logo.png` だけ。クライアント JS やサーバーソースはなし。
- `/api/v2` — `{"latest":true,"deprecated":false}`。
- `GET /api/v2/properties/web` — 概要（`client`、`browser`）を返す。
- `POST /api/v2/properties/{web|windows|mac|linux}` — 完全な `properties`、`encoded`、`extra_gateway_properties`、`metadata` を返す。
- ウォームアップ応答: `{"message":"Resource not yet loaded; try again later","retry_after":3.0}`。
- バリデーション: `browser=brave` は拒否され、許可値は `chrome`、`firefox`、`safari`、`edge`。
- `browser=edge` はウォームアップ応答を返す場合がある。
- Safari web properties はある probe で UA が文字化けして返ったため、cordapi の Safari UA は信用しない。

#### api.sockets.lol

- 公開リポジトリ `Probabilities/Discord-Api` にはドキュメントのみで、サーバー実装は含まれていません。
- `/discord/build`:
  - トップレベルに `build`、`mobileBuild`、`clients`。
  - clients は `Discord`（stable）、`DiscordPTB`、`DiscordCanary` で、それぞれ `encoded` / `decoded` を持つ。
  - decoded には `os_build_revision`、`os_version_is_release`、`native_build_number`、`browser_version`、Electron/Chromium UA 情報、チャンネル別 build number が含まれる。
- `/discord/scraped`: 公開 `GLOBAL_ENV` 相当の値（`BUILD_NUMBER`、`VERSION_HASH`、`RELEASE_CHANNEL`、各エンドポイント）。
- `/browsers`: Chrome、Edge、Firefox、Safari、Chrome Android、Safari iOS、Firefox Android、Samsung Internet、Opera のバージョン。
- 観測された不一致: cordapi は Chrome 160、sockets `/browsers` は Chrome 159、Chrome 公式 version API は 160.0.8195.45。コードは cordapi + manifest を主、sockets をチャンネル固有/native/フォールバックに使用します。

#### Discord Web 起動フロー

- `/app` は `window.GLOBAL_ENV = {...}</script>`（末尾にセミコロンなし）を返し、`BUILD_NUMBER`、`VERSION_HASH`、`RELEASE_CHANNEL`、`API_VERSION`、各エンドポイント、ネストしたオブジェクト、`Date.now()` を含む。
- `/login` は REST で使う Cloudflare Cookie を設定する。
- `/experiments?with_guild_experiments=true` は `fingerprint`、`assignments`、`guild_experiments` を返す。現在の応答では `installation` を省略することがある。
- `/apex/experiments?surface=2` は `assignments` を返し、時々 `installation` を含む。READY の `apex_experiments.installation` にも存在し得る。
- 実際の Web JS から確認:
  - ブラウザ検出 `eh()`（XSP `browser` に使用）。
  - Desktop XSP の構築（OS、release channel、client version、os_version/os_sdk_version、os_version_is_release、arch、client_launch_id など）。
  - REST インターセプターは fingerprint 保持時、認証済みリクエストにも `X-Fingerprint` を設定する。
  - context がある場合 `X-Context-Properties` を base64 JSON で設定。experiments は `{"location":"Login"}`。
  - 任意ヘッダー `X-Routing-Key`、`X-Discord-TC`、`X-Failed-Requests`。
  - QoS heartbeat は `ver: 32`。
  - 起動 science イベントと `app_ui_viewed` のリソースサイズフィールド。
  - `client_uuid` は24バイトレイアウト（seed low/high、random prefix、creation time low/high、sequence）。

#### Phoenix Development 2.0.101991 パッケージ

Phoenix Development 2.0.101991 の `DiscordDevelopment.exe` の静的解析:

- Rust/GPUI ネイティブバイナリ。GPUI vendor パスと `libdiscord` のパス（`crates/identity/src/startup.rs`、`client_versions.rs`）が埋め込まれている。
- バイナリ内の UA テンプレート文字列:
  `Mozilla/5.0 (` + platform token + `) AppleWebKit/537.36 (KHTML, like Gecko) discord/` + host + ` Chrome/152.0.7977.169 Electron/44.12.1 Safari/537.36`。
- バイナリには Electron フォールバック host version `1.0.9274`、`0.0.421`、`1.0.175` とモバイル `360.0`、`360.7` が埋め込まれている。現在の Phoenix Development manifest の host version は `2.0.101991`。
- `WebSuperProperties` のフィールド一覧を確認（上記 Phoenix セクション参照）。
- ヘッダー名ブロックで `Referer`、`Sec-Fetch-*`、`User-Agent`、`X-Super-Properties`、`Accept-Language`、`X-Discord-Locale`、`X-Debug-Options`、`X-Routing-Key` を確認。`Sec-CH-UA` はなし。
- IDENTIFY フィールド名として `capabilities`、`properties`、`presence`、`compress`、`client_state`、`qos_token`、および追加 `client_state` キーを確認。
- science イベント名として `session_start_client`、`app_ui_viewed`、`ready_payload_received`、`dm_list_viewed` が存在し、`libdiscore_loaded` は存在しない。
- Phoenix プロファイルでは `capabilities` に `30717` を使用。実行時の値はビルドにより変わる可能性がある。

#### Electron Development 1.0.1065 パッケージ

- `app.asar` には `bundle.js`（ブートストラッパー）、`splash`、`package.json`、データが含まれ、`discord_desktop_core/core.asar` もブートストラッパーでした。Web UI 本体は実行時に `discord.com/app` から読み込まれます。
- `build_info.json`: releaseChannel `development`、version `1.0.1065`、sentryDist `development-win-x64`。
- `resources/bootstrap/manifest.json` は native modules を列挙（ブートストラップ段階ではすべて version 0）。
- `discord_desktop_core` モジュールを別途ダウンロード（圧縮 504 KiB）し、`core_files/bundle.js`、`mainScreenPreload.js` を確認。Web identity コードは `/app` から取得される Web アプリ側にあるため、ここには含まれていませんでした。

### D. モジュール別の実装詳細

- `models.py`: 全 static client フィールド、extra properties、gateway client_state、フラグ（`uses_cookies`、`uses_client_hints` 等）、`with_overrides()`、locale/accept-language/Discord-locale helper を持つ frozen `Profile`。
- `properties.py`:
  - `generate_launch_signature()` は12個の client-mod ビット（`CLIENT_MOD_BITS`）をマスク。
  - `generate_mobile_launch_signature()` はナノ秒風の10進文字列。
  - `chromium_brand_versions()` / `sec_ch_ua()` は Chromium の決定的 GREASE ブランド順を再現。
  - `chromium_client_hints()`、`firefox_client_hints()`、`safari_client_hints()`。
  - `build_super_properties()` は profile kind ごとに分岐し、Phoenix の検証済みフィールド順を Electron/web と別に出力。
  - `encode_super_properties()` はコンパクト JSON + base64。
- `catalog.py`:
  - 全60プロファイル: web 30、desktop 24、mobile app 6。
  - ブラウザ UA builder、platform token、ブラウザ検出、client hints、TLS target。
  - Desktop channel: stable/ptb/canary/development × windows/macos/linux の Electron と Phoenix。
  - Mobile: Android googleRelease/betaRelease/canaryRelease と Samsung device profile、iOS/ipad、Android `android_version_code()` 計算式。
  - `standard`、`phoenix`、`ptb`、`canary`、`development`、`samsung`、`android`、`iphone` などのエイリアス。
- `identity.py`:
  - `Identity` のセッション状態（`launch_id`、`launch_signature`、`heartbeat_session_id`、`device_vendor_id`、`installation_id`、`fingerprint`、Cookie、locale、timezone、app_state、analytics_token、user_id、session_id）。
  - 30分の heartbeat ローテーション（`rotate_heartbeat_if_needed`）。
  - `rest_headers()` は fingerprint をデフォルトで含め、Cookie はブラウザ/Desktop の REST のみ、installation ID は保持時に含める。
  - `gateway_connect_headers()` はブラウザヘッダーを Cookie なしでミラー。
  - `gateway_identify()` は profile の `gateway_client_state`、`extra_gateway_properties`、installation ID、capabilities、presence、compress、qos token を統合。
  - `qos_heartbeat_payload()` のデフォルト version 32、`time_spent_payload()` の OP41。
  - `apply_experiments()`、`apply_apex_experiments()`、`apply_ready()`。
- `providers.py`:
  - 429/5xx/ウォームアップ `retry_after` 対応の `request_json()`。
  - gzip/deflate/zstd/brotli 用の `decode_body()` / `read_urllib_body()`。urllib ではデコード可能なエンコーディングのみ広告。
  - `fetch_cordapi_properties()`、`fetch_sockets_build()`、`fetch_sockets_scraped()`、`fetch_sockets_browsers()`。
  - 括弧バランス対応の `parse_global_env()`。
  - `fetch_discord_environment()` は `/app` 優先、sockets scraped フォールバック。
  - `fetch_apex_experiments()` は installation を保存。
- `fetch.py`:
  - `fetch_info_properties()` ラッパー。
  - app/Phoenix manifest 用 `fetch_update_version()`。
  - Chrome/Firefox/Edge version fetcher。
  - `refresh_profile()` は cordapi + manifest + sockets を統合。PTB/Canary のチャンネル固有 native/Electron/build は sockets から、Safari バージョンも sockets から、Phoenix は検証済み UA テンプレートを使用。
  - `fetch_identity_seed()` はログイン Cookie、`X-Context-Properties` 付き `/experiments`、fingerprint/installation/Cookie 保存、任意で apex を実行。
- `render.py`:
  - `RenderMetrics` dataclass と実キャプチャ由来のサンプルフォールバック。
  - `fetch_render_metrics()` は `/app` アセットを解析し、CSS/JS をサンプリング（デフォルト最大120）、thread pool で compressed/uncompressed サイズを計測。
  - `bootstrap_identity()` は refresh → env → seed → apex → render metrics（Phoenix はスキップ）を統括。
- `science.py`:
  - `ClientUUID` 24バイト生成。
  - `ScienceSession` の base properties、起動イベント、`app_ui_viewed`、`ready_payload_received`、`dm_list_viewed`、`connection_resumed`、`reset`、`payload`、`submit`。
  - Phoenix は `libdiscore_loaded` をスキップ。compression algorithm は identity の gateway URL から zstd-stream / zlib-stream を選択。
- `detect.py`: macOS plist / Linux コマンドによるローカルブラウザ・Discord Desktop バージョン検出。
- `transport.py`: `create_tls_session()` / `create_http_session()` で `curl_cffi`、`impit`、`primp`、`rnet`、`wreq`、`tls_client` を選択。profile からバックエンド target へのマッピング、自動選択、Cookie 捕捉、`create_curl_session()` 互換を提供。
- `handoff.py`: REST-only `/auth/handoff` create と `/auth/handoff/exchange`、`HandoffError`、Set-Cookie の `Identity.cookies` へのマージ、token の repr 伏せ字、429/5xx `retry_after` リトライ、選択した TLS バックエンド、urllib フォールバック。
- `cli.py`: list/show/headers/seed/detect/session/bootstrap/science/handoff。トークンと analytics token はデフォルトで伏せ字。handoff は `--confirm-live` 必須。

### E. 実装中に見つかったバグと修正

- `Identity.__init__` で `timezone` 変数が `datetime.timezone` を隠していた → import を `dt_timezone` に変更。
- Mobile web profile が `Profile.mobile` のせいで数値 launch signature を使っていた → `kind == "mobile_app"` のみ数値に修正。
- `samsung_internet` の profile id にアンダースコアが入っていた → `samsung-internet-android` に正規化。
- `parse_global_env()` の正規表現が末尾セミコロンを要求していたが、実 `/app` HTML は `}</script>` で終わる → 括弧バランスパーサーに変更。
- urllib が Discord の gzip/zstd 応答を解凍せず `/app` と `/apex/experiments` で `UnicodeDecodeError` → `decode_body()` / `read_urllib_body()` と `URLLIB_ACCEPT_ENCODING` で修正。
- `/experiments` と `/apex/experiments` が `installation` を省略する場合がある → `apply_ready()` と `apply_apex_experiments()` を追加。
- Phoenix profile は当初 `Discord/<version>` UA を推測し Electron フィールドなしだった → バイナリ解析で `discord/<host> Chrome/152.0.7977.169 Electron/44.12.1`、検証済み XSP フィールド、capabilities 30717、client_state、Sec-CH-UA なし、science の `libdiscore_loaded` なしに修正。
- Electron desktop の `tls_impersonate` を `chrome154` → Chromium 152 に合わせて `chrome152` に変更。
- Desktop の `os_version_is_release` が Windows のみだった → 実 Web JS に合わせ Electron/Phoenix で true に。
- 認証済み REST が当初 `X-Fingerprint` を省略していた → 実 Web JS 同様、保持時はデフォルトで含めるよう変更。
- `/experiments` に `X-Context-Properties` がなかった → `base64({"location":"Login"})` を追加。
- QoS heartbeat デフォルトが古い `discord.py-self` 由来の 27 だった → 現行 Web JS の 32 に更新。
- Render アセットのサンプリングが `/app` の後方にある CSS を拾わず JS だけになっていた → CSS 枠を確保する選択に修正。
- テスト数は初期13件から provider/render/science/Phoenix/QoS/READY/CLI ケース追加で23/24/25、handoff・profile override ケース追加で39件、TLS バックエンドのマッピング/選択/セッション正規化ケース追加で54件に増加。

### F. 検証履歴

- 単体/モックテスト: 54件成功（identity catalog、headers/cookies/fingerprint、Gateway IDENTIFY、heartbeat rotation、experiments、refresh fallback、cordapi warm-up retry、sockets merge、Safari sockets fallback、GLOBAL_ENV parse、READY metadata、Phoenix verified identity、QoS ver32、render metrics sample、science startup sequence、bootstrap mock、CLI redaction、handoff create/exchange/flow・エラー・Cookie・CLI redaction、profile override の hints/TLS 再計算、TLS バックエンドのマッピング/選択/セッション正規化）。
- 公開ライブ E2E（トークンなし）: cordapi GET/POST、sockets `/discord/build` `/discord/scraped` `/browsers`、`/app` GLOBAL_ENV、ログイン Cookie、`/experiments`、`/apex/experiments`、render metrics（120アセット、compressed 5,015,045 / uncompressed 18,472,419 bytes）、Web/Phoenix/Electron Development profile 生成、Gateway HELLO op10（heartbeat 41250）を IDENTIFY なしで確認。
- Handoff 未認証プローブ（トークンなし）: exchange の `TOKEN_INVALID` / `BASE_TYPE_REQUIRED` / `CONTENT_TYPE_INVALID`、create の `401`/`0`、応答 Cookie、exchange の `Authorization` 無視を確認。
- Handoff 認証付き E2E（2026-12-21、検証用 Chrome 142 token。保存/出力なし）: same-profile Chrome 142 handoff、Chrome 142 → Desktop handoff、Desktop Gateway READY（op10 heartbeat 41250）、+20秒/+40秒の Desktop/source REST 200、`/auth/sessions` の新規 Discord Client セッションを確認。さらに Chrome 142 → Desktop → Firefox → Edge → iPhone → Android の連鎖 handoff が全ホップ成功し、6 token すべて +20秒後も REST 200、Firefox / Edge / Discord iOS / Discord Android セッションを確認。
- 一般の認証付き E2E は未実施: この handoff 検証以外の実トークンログイン/IDENTIFY は行っておらず、認証情報探索も行っていません。


