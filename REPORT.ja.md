# Discord Identity / Handoff / Public API 検証レポート

- 作成日: 2026-12-21
- 対象: `discord-identity`（Python ライブラリ + Cloudflare Workers API）
- 公開 API: `https://mee.bar/api`
- 検証に使ったトークン: この検証のために明示的に提供された使い捨て検証用トークンのみ
- 注意: 本レポートにトークン、Cookie、ユーザー ID、セッション ID は記載していません。検証プロセスでもトークンの保存・ログ出力は行っていません。

---

## 1. エグゼクティブサマリー

1. Discord の認証トークンは、**発行元クライアントの identity**（User-Agent、client hints、`X-Super-Properties`、TLS、Cookie、Gateway IDENTIFY など）に強く結び付いています。
2. REST のみの `/auth/handoff` → `/auth/handoff/exchange` を、Chrome 142 Windows で取得された検証用トークンに対して実行し、以下を確認しました。
   - Chrome 142 → Chrome 142 の handoff 成功
   - Chrome 142 → Discord Desktop（Electron stable）の handoff 成功
   - 交換後の Desktop トークンで **Gateway READY** まで成功
   - 交換後 20 秒 / 40 秒時点で Desktop / source 双方の REST が 200
   - `/auth/sessions` にターゲットクライアントのセッションが追加
3. さらに連鎖 handoff:
   - `Chrome 142 → Desktop → Firefox → Edge → iPhone → Android`
   - 全 5 ホップで create / exchange が成功
   - 各ターゲットの新トークンで `/users/@me` が 200
   - 6 つのトークンすべてが +20 秒時点で REST 200
   - `/auth/sessions` に Firefox / Edge / Discord iOS / Discord Android のセッションが追加
4. 追加で、すべて Chrome 142 Windows UA で取得された 9 トークンを検証しました。
   - T1 は検証開始時点で `401`（既に無効）。残り T2〜T9 の 8 トークンは生存。
   - T2〜T9 の 8 アカウントすべてで same-profile handoff および 5 ホップ連鎖 handoff が成功。
   - 各アカウントの最終 6 トークン（source + Desktop / Firefox / Edge / iPhone / Android）すべてが REST 200。
   - T2〜T9 の source token は REST 200 かつ Gateway READY 8/8。
   - T2 の連鎖先 Gateway は Desktop / Firefox / iPhone が READY、Edge / Android は `op9`（INVALID_SESSION）。レート制限解除後の追検証では、Edge / Android とも新規の直接 handoff で READY に成功し、以前の `op9` は再現しませんでした。
   - handoff exchange の連続実行で `429` / `retry_after: 3595.758` 秒のレート制限に到達。
   - レート制限解除後の追検証: T1〜T9 はすべて REST 200、Edge / Android への新規直接 handoff は両方とも Gateway READY、Edge / Android の target / source は +20秒/+60秒とも REST 200、handoff token 再利用は `400 TOKEN_INVALID` ではなく `429`（`retry_after` 1.451秒、その後 3596.615秒）でした。
5. 公開 API `https://mee.bar/api` は **API キー不要・Discord token 不要**で、60 profile と任意 UA / 任意 XSP 上書きに対応しています。
   - 全 60 profile の Python パリティテスト成功
   - 全 60 profile の UA パース / round-trip テスト成功
   - API の token / Cookie 拒否、CORS、UA 導出、XSP 上書きをテスト済み
6. 実トークンを使い、API が生成した Chrome 142 headers で `/users/@me`、`/auth/handoff`、Desktop への exchange まで成功しました。9 トークン検証でも、T2〜T9 の source 確認と handoff create に API 生成 headers を使用しました。
7. 以前の「Chrome 由来 handoff token は失効する」という観測は、少なくとも今回の検証では再現しませんでした。当時は UA / client hints / XSP / TLS の不一致が原因だった可能性があります。ただし検証は 8 アカウント・限定的な時間範囲であり、普遍的な保証ではありません。
8. Chrome バージョン差の調査: 公開報告はクロスクライアントや UA/TLS のバージョン乖離を警告していますが、Chrome 148 vs 149 を直接検証した報告は見つかりませんでした。提供された Chrome 142 トークンと handoff で作成した Chrome 148 トークンを使い、Chrome 143/149 identity および 148 → 149 を検証したところ、すべて REST 200 かつ Gateway READY、exact source/target identity も +10秒後まで 200 でした。今回の検証ではバージョン差単独による失効は観測されませんでした。詳細はセクション 10。

---

## 2. 背景と問題設定

### 2.1 トークンとクライアント identity の結び付き

`dolfies/discord.py-self#954` を中心とする 2026 年 12 月の報告では、次のような挙動が確認されています。

- Chrome / Brave / Firefox / Desktop など、発行元と異なるクライアント identity でトークンを使うと、短時間で `401` や Gateway `4004` になる。
- 元のブラウザ / アプリのセッションまでログアウトすることがある。
- UA だけでなく、`Sec-CH-UA`、`X-Super-Properties`、Cookie、`launch_signature`、`client_heartbeat_session_id`、`client_app_state`、`client_build_number`、TLS 指紋などが関係する。

本プロジェクトは、トークンの発行元に一致する identity を一貫して生成することを目的としています。

### 2.2 handoff の仕組み

Discord の authentication handoff は、認証状態を別クライアントへ移すための 2 段階の REST フローです。

1. `POST /api/v9/auth/handoff`
   - 認証: 元クライアントの `Authorization` 必須
   - body: `{"key": "<UUID>"}`
   - 応答: `{"handoff_token": "..."}`
2. `POST /api/v9/auth/handoff/exchange`
   - 認証: 不要（`Authorization` を送らない）
   - header: `Content-Type: application/json` 必須
   - body: `{"key": "...", "handoff_token": "..."}`
   - 応答: `{"token": "...", "user": {...}}`

handoff token は single-use で、作成元と同一 IP からのみ exchange 可能とされています（Discord Userdoccers）。

---

## 3. 実装概要

### 3.1 Python ライブラリ（`discord_identity/`）

- 60 profile のカタログ（web / desktop / mobile app）
- `Identity` が REST headers、XSP、Gateway upgrade headers、IDENTIFY、OP40/OP41、science を一貫生成
- `handoff.py` が REST-only `/auth/handoff` / `/auth/handoff/exchange` を実装
  - source identity で create
  - target identity で exchange
  - exchange 応答の `Set-Cookie` を target `Identity.cookies` にマージ
  - token / handoff token の repr / CLI 出力伏せ字
  - 429 / 5xx の `retry_after` リトライ
  - `auto` で利用可能な TLS バックエンドがない場合は urllib にフォールバック
- `transport.py` が `create_tls_session()` / `create_http_session()` で `curl_cffi`、`impit`、`primp`、`rnet`、`wreq`、`tls_client` を提供。`auto` は対応する profile で `impit` を優先し、`curl_cffi` にフォールバックする。handoff、identity seeding、`/apex/experiments`、`/science` 送信、`/app` bootstrap、CLI `--tls-backend` に統合済み。
- `get_profile()` の上書きで web / desktop / mobile の UA・バージョンを変更した場合、client hints / `tls_impersonate` / `client_version` などを再計算する（以前は profile の旧値が残る潜在バグがあった）
- CLI: `handoff create|exchange|flow`（ライブ実行は `--confirm-live` 必須）

### 3.2 公開 API（`worker/`、`https://mee.bar/api`）

- API キー不要、Discord token 不要
- 返すもの:
  - `properties`: X-Super-Properties オブジェクト
  - `encoded`: base64 XSP
  - `headers`: REST headers（`Authorization` / `Cookie` なし）
  - `gateway`: URL、upgrade headers、token を除いた IDENTIFY、OP40/OP41
  - `profile`: 実効 profile の説明
  - `metadata`: token-free / override 状態
- 主なエンドポイント:
  - `GET /` — ランディング/ドキュメントページ
  - `GET /api` — API 情報とエンドポイント一覧
  - `GET /api/v1/health`
  - `GET /api/v1/platforms` / `GET /api/v1/platforms/:platform`
  - `GET /api/v1/profiles`（`facets` 付き。`?kind=`、`?platform=`、`?family=`、platform alias、不正フィルタは `400 invalid_filter`）
  - `GET /api/v1/profiles/:profile`
  - `GET|POST /api/v1/properties/:profile`（`/api/v2/properties/:profile` も同じ）
  - `GET|POST /api/v1/identity/:profile`
  - `GET|POST /api/v1/identity`（`?profile=` / body `profile`）
- 任意 UA / XSP 対応:
  - `user_agent` を渡すと UA から profile を導出し、バージョン、client hints、`tls_impersonate` を再計算
  - 対応 UA: Chrome / Edge / Opera / Samsung Internet / Firefox / Safari / Chrome iOS / Firefox iOS / Discord Desktop（Electron）/ Phoenix / Discord Android / iOS アプリ
  - `xsp` / `super_properties` / `xsp_b64` で XSP の任意フィールドを上書き
  - 上書きは `properties` / `encoded` / headers / IDENTIFY に反映
  - `xsp.browser_user_agent` は `user_agent` 未指定時の UA 導出にも使用
- token / Cookie の扱い:
  - レスポンスに `Authorization` / `Cookie` を含めない
  - query / body の `token`、`authorization`、`cookie(s)`、`access_token`、`handoff_token` などを `400` で拒否
  - 公開 Worker に `/auth/handoff` は置かない

---

## 4. 検証方法と結果

### 4.1 自動テスト

| 対象 | コマンド | 結果 |
|---|---|---|
| Python | `python3 -m compileall -q .` + `python3 -m unittest discover -s tests -v` | **70 tests passed** |
| Worker | `cd worker && npm test` | **89 tests passed** |

Worker の 89 テストの内訳:

- 全 60 profile の Python パリティ（XSP、encoded、REST headers、Gateway headers、IDENTIFY、OP40/OP41、describe）
- 全 60 profile の UA パース / `applyUserAgentToProfile` round-trip
- 安定 profile の `profileFromUserAgent` 導出
- Chrome 142 の client hints / TLS target 検証
- API テスト（profiles、identity、properties、CORS、エラー、token/Cookie 拒否、任意 UA、XSP 上書き、XSP session fields 同期、XSP バリデーション）
- プラットフォーム/OS テスト（`/api/v1/platforms`、`/api/v1/platforms/:platform`、alias、フィルタ検証、facets、OS 別サンプル、OS 別 identity/properties/tls、ランディングページの OS タブ）
- QoS heartbeat の文字列 version 変換、`gatewayUrl(null)` の null 安全化

### 4.2 未認証 API 契約の実 API プローブ

Discord の認証不要エンドポイントに対して、トークンなしで確認しました。

| リクエスト | 結果 |
|---|---|
| `POST /api/v9/auth/handoff/exchange` に不正 `handoff_token` | `400` / code `50035` / `handoff_token: TOKEN_INVALID` |
| `key` 欠落 | `400` / `BASE_TYPE_REQUIRED` |
| `handoff_token` 欠落 | `400` / `BASE_TYPE_REQUIRED` |
| `Content-Type: application/json` なし | `400` / `CONTENT_TYPE_INVALID` |
| exchange に不正な `Authorization` を付与 | body 検証が行われ、`Authorization` は無視される |
| create を未認証または不正 `Authorization` で実行 | `401` / code `0` |
| create を Cookie のみで実行 | `401` / code `0` |
| exchange 応答 | エラー時も `__dcfduid` / `__sdcfduid`（および環境により `_cfuvid`）の `Set-Cookie` を設定 |

`/login/handoff?handoff_token=...&handoff_key=...` は SPA HTML を返し、読み込まれる公開 JS チャンクからは exchange 呼び出し箇所を特定できませんでした（`web.js` に endpoint 定義のみ）。

### 4.3 実トークンでの handoff 検証（Chrome 142 Windows）

使用 identity:

- UA: `Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36`
- `Sec-CH-UA`: `"Chromium";v="142", "Google Chrome";v="142", "Not_A Brand";v="99"`
- `tls_impersonate`: `chrome142`
- XSP: `browser_version=142.0.0.0`、`client_build_number=698700`、locale `en-US`、timezone は実行環境（Asia/Dubai）

| 手順 | 結果 |
|---|---|
| source `/users/@me` | `200` |
| Chrome 142 → Chrome 142: `/auth/handoff` create | 成功（handoff_token 61 文字） |
| Chrome 142 → Chrome 142: exchange | 成功（新 token 72 文字） |
| 交換後 token の `/users/@me` | `200` |
| source token の `/users/@me` | `200` |
| Chrome 142 → Desktop (`discord-desktop-stable-windows`): create | 成功 |
| Chrome 142 → Desktop: exchange | 成功 |
| Desktop token の `/users/@me` | `200` |
| Desktop token の Gateway | HELLO op10（heartbeat 41250）→ IDENTIFY → **READY 受信**（user / analytics_token / session 系フィールドあり） |
| +20 秒 / +40 秒時点 | Desktop token `200`、source token `200` |
| `/auth/sessions` | `Discord Client` セッションが追加 |

### 4.4 連鎖 handoff 検証

`Chrome 142 → Desktop → Firefox → Edge → iPhone → Android` を、各ホップで直前のトークンを次の source token として実行しました。

| ホップ | create | exchange | 新 token `/users/@me` | 備考 |
|---|---|---|---|---|
| Chrome 142 → Desktop | 成功 | 成功 | `200` | `discord-desktop-stable-windows` |
| Desktop → Firefox | 成功 | 成功 | `200` | `firefox-windows` |
| Firefox → Edge | 成功 | 成功 | `200` | `edge-windows` |
| Edge → iPhone | 成功 | 成功 | `200` | `discord-ios` |
| iPhone → Android | 成功 | 成功 | `200` | `discord-android` |

追加確認:

- 全 6 トークン（Chrome 142 / Desktop / Firefox / Edge / iPhone / Android）が、連鎖完了時点および **+20 秒後** に `/users/@me` で `200`
- `/auth/sessions` に以下のクライアントセッションを確認
  - Windows `Discord Client`
  - Windows `Firefox`
  - Windows `Edge`
  - `Discord iOS`
  - `Discord Android`
  - 既存の Chrome セッションも残存
- 単一トークン検証では、連鎖の Gateway READY は Desktop ホップのみ確認。9 トークン検証での Gateway 結果は 4.5 を参照。

### 4.5 9トークン追加検証（Chrome 142 UA 取得）

追加で提供された 9 トークン（T1〜T9、すべて同じ Chrome 142 Windows UA で取得）を検証しました。

#### 4.5.1 source token の生存

| Token | source `/users/@me` | 備考 |
|---|---|---|
| T1 | `401` | 検証開始時点で既に無効。以降の検証対象から除外 |
| T2 | `200` | 以降の連鎖 handoff を実施 |
| T3 | `200` | 〃 |
| T4 | `200` | 〃 |
| T5 | `200` | 〃 |
| T6 | `200` | 〃 |
| T7 | `200` | 〃 |
| T8 | `200` | 〃 |
| T9 | `200` | 〃 |

- T2〜T9 は 8 つの異なるアカウントでした（ユーザー ID は非表示）。
- source 確認には `https://mee.bar/api/v1/identity` が `user_agent`（Chrome 142）から生成した headers を使用しました。

#### 4.5.2 8アカウントの連鎖 handoff

T2〜T9 の各アカウントで、`Chrome 142 → Desktop → Firefox → Edge → iPhone → Android` を実行しました。

| Token | source | Chrome→Desktop | Desktop→Firefox | Firefox→Edge | Edge→iPhone | iPhone→Android | 最終 6 token REST |
|---|---|---|---|---|---|---|---|
| T2 | 200 | 200 | 200 | 200 | 200 | 200 | すべて 200 |
| T3 | 200 | 200 | 200 | 200 | 200 | 200 | すべて 200 |
| T4 | 200 | 200 | 200 | 200 | 200 | 200 | すべて 200 |
| T5 | 200 | 200 | 200 | 200 | 200 | 200 | すべて 200 |
| T6 | 200 | 200 | 200 | 200 | 200 | 200 | すべて 200 |
| T7 | 200 | 200 | 200 | 200 | 200 | 200 | すべて 200 |
| T8 | 200 | 200 | 200 | 200 | 200 | 200 | すべて 200 |
| T9 | 200 | 200 | 200 | 200 | 200 | 200 | すべて 200 |

- 各セルの値は、exchange 後の新 token で `/users/@me` を叩いた結果です。
- 全 8 アカウント・40 ホップすべてで create / exchange が成功し、各ホップの新 token が `200` を返しました。
- 各アカウントの最終 6 トークン（source + 5 ターゲット）が検証直後に `200`。
- T2 では same-profile `Chrome 142 → Chrome 142` も成功（target REST 200）。

#### 4.5.3 Gateway READY

- **source token T2〜T9**: 8/8 で Gateway READY（HELLO op10 → IDENTIFY → READY、user / analytics_token / session_id あり）。
- **T2 の連鎖先**（Gateway テスト直前の REST `/users/@me` は全ターゲット 200）:

| Target | Gateway READY | 備考 |
|---|---|---|
| Desktop | 成功 | READY 受信 |
| Firefox | 成功 | READY 受信 |
| Edge | 失敗 | `op9`（INVALID_SESSION, `d: false`） |
| iPhone | 成功 | READY 受信 |
| Android | 失敗 | `op9`（INVALID_SESSION, `d: false`） |

- Edge / Android は Gateway テスト直前の REST `/users/@me` が `200` でしたが、Gateway は `op9` を返しました。レート制限解除後の追検証では、`edge-windows` / `discord-android` への新規直接 handoff が両方とも Gateway READY に成功し、以前の `op9` は再現しませんでした。原因は未確定です。

#### 4.5.4 エラー系

- **誤った key**: `400` / code `50035` / `Invalid Form Body`。
- **誤 key の後に正しい key で exchange**: 成功（target REST 200）。誤 key は handoff token を消費しませんでした。
- **handoff token 再利用**: 1 回目の exchange は成功し、target REST は 200。2 回目の exchange は `429` / `retry_after: 1.451` 秒を返し、待機後の再試行では `429` / `retry_after: 3596.615` 秒を返しました。`400 TOKEN_INVALID` は確認できず、再利用はレート制限を引き起こしました。
- **エラー検証後の source token**: `200`。

#### 4.5.5 レート制限

- 9 トークン検証の終盤、`/auth/handoff/exchange` が `429` を返し、`retry_after` は **3595.758 秒（約 1 時間）** でした。
- 大量の handoff を短時間に実行するツールは、このレート制限を前提に待機・直列化・再開が必要です。
- レート制限到達後は handoff 作成を停止し、既存の source token に対する REST / Gateway の読み取り検証のみ継続しました。

#### 4.5.6 追加の安定性確認

- T2〜T9 の source token は、連鎖検証と追加の Gateway 検証の後もすべて REST 200 でした。
- T2〜T9 の source token は Gateway READY 8/8 でした。
- 連鎖先トークンの +20 秒 / +60 秒安定性は、レート制限到達と検証スクリプトのセッション終了により全アカウントでは未取得です。単一トークン検証では Desktop / source の +40 秒、連鎖 6 トークンの +20 秒を確認済みです。

#### 4.5.7 レート制限解除後の追検証

レート制限解除後、同じ Chrome 142 Windows UA のトークンで再検証しました。トークンはメモリ内でのみ読み込み、出力・保存していません。

- **未認証 exchange**: 不正な handoff token は `400` / code `50035` / `TOKEN_INVALID` を返し、通常リクエストに対するレート制限が解除されていることを確認。
- **source token**: T1〜T9 すべてが `/users/@me` `200`（T1 は前回 `401` でした）。
- **Edge target**（`edge-windows`）: 新規 `Chrome 142 → Edge` handoff の create/exchange 成功、target REST `200`、Gateway READY（HELLO op10 → IDENTIFY → READY、user / analytics_token / session_id あり）。
- **Android target**（`discord-android`）: 新規 `Chrome 142 → Android` handoff の create/exchange 成功、target REST `200`、Gateway READY。READY は圧縮バイナリフレームで、zstd で正常にデコードできました。
- **安定性**: Edge / Android の target token と source token は +20 秒 / +60 秒とも REST `200`。
- **再利用挙動**: 1 回目 exchange 成功。即時の 2 回目 exchange は `429` / `retry_after: 1.451` 秒、待機後の再試行は `429` / `retry_after: 3596.615` 秒。`400 TOKEN_INVALID` は確認できませんでした。
- **検証後の source 状態**: T1〜T9 すべて `/users/@me` `200`。

### 4.6 公開 API の実トークン検証

`https://mee.bar/api` の API が生成した Chrome 142 headers を実トークンに適用して確認しました。

| 確認 | 結果 |
|---|---|
| `POST /api/v1/identity` に `user_agent`（Chrome 142） | `200`、profile `chrome-windows`、`browser_version=142.0.0.0`、`tls_impersonate=chrome142`、`Sec-CH-UA` 142、`profile_source=user_agent` |
| レスポンスに `Authorization` / `Cookie` | 含まれない |
| `gateway.identify.d.token` | 含まれない |
| `POST /api/v1/identity/chrome-windows` に `xsp` 上書き | `200`、`properties` / `encoded` / IDENTIFY に反映、`xsp_overridden=true` |
| API 生成 headers + 実トークンで `/users/@me` | `200` |
| API 生成 headers + 実トークンで `/auth/handoff` create | `200` |
| Desktop identity で exchange | 成功 |
| Desktop token で `/users/@me` | `200` |
| 検証後の source token `/users/@me` | `200` |

### 4.7 公開 API の token / Cookie 拒否

`https://mee.bar/api` で確認:

- `?token=...` / `?authorization=...` / `?cookies=...` / `?access_token=...` → `400` / `tokens_not_accepted`
- POST body の `handoff_token` など → `400` / `tokens_not_accepted`
- エラーレスポンスに送信した値は含まれない
- `Authorization` header を付けて API を呼んでもレスポンスに転送されない
- CORS preflight → `204`

### 4.8 運用上の観測（Cloudflare エッジ）

検証中に、`https://mee.bar/api` への **Python urllib の既定 User-Agent**（`Python-urllib/3.14`）リクエストが Cloudflare エッジで `403`（`error code: 1010`）になることを確認しました。

- `curl`、Python `requests`、カスタム User-Agent は `200`
- `curl_cffi` の一部 TLS impersonation で接続リセットが観測された回あり（再試行では成功）
- これは Worker ではなく Cloudflare ゾーンのボット / ブラウザ整合性チェックによるもので、公開 API を Python クライアントから広く使う場合はゾーン側の設定確認が必要です。

### 4.9 任意 UA / XSP の実 API 検証

`https://mee.bar/api` に対して、任意 UA / XSP 対応の実 API 検証を **981 チェック**実行し、**失敗 0** でした。

| 項目 | 結果 |
|---|---|
| 全 60 profile の `profile` + `user_agent` 指定 | 60/60 成功。profile / UA / XSP / encoded / headers / IDENTIFY の整合、`Authorization` / `Cookie` / `token` 非包含を確認 |
| 曖昧でない stable profile の `user_agent` のみ指定 | 27/27 成功（profile 導出、`metadata.profile_source=user_agent`） |
| カスタム UA 10 ケース | 10/10 成功（Chrome 142 / Chrome 143 macOS / Edge 142 / Firefox 161 / Safari 27 / Chrome Android 145 / Desktop custom / Phoenix custom / Android custom / iOS custom） |
| XSP 上書き | `xsp` の任意フィールド、`browser_version`、session fields（launch ID / signature / heartbeat / app_state / locale / device_vendor_id）同期、`xsp_b64`、headers / IDENTIFY / OP41 への反映を確認 |
| 拒否・エラー | `token` / `cookie(s)` の query/body を 400 で拒否（値はエコーしない）、未知 UA 400、profile 不一致 400 |

### 4.10 潜在バグの修正

| 対象 | 修正内容 |
|---|---|
| Python `get_profile()` | web profile の `browser_version` / `browser_major` / `user_agent` 上書き時に client hints と `tls_impersonate` を再計算。desktop / mobile の UA 上書きでも `client_version` / `client_build_number` / hints / TLS を更新 |
| Worker `Identity` | `xsp` で `client_launch_id` / `launch_signature` / `client_heartbeat_session_id` / `client_app_state` / `system_locale` / `device_vendor_id` を上書きした場合、`identity` オブジェクト・headers・OP41 にも同期 |
| Worker validation | `xsp.browser_user_agent` が文字列でない場合を 400 で拒否。POST body のサイズ判定をバイト基準に修正 |
| Worker `Identity` | QoS heartbeat の `version` 文字列を数値化。`gatewayUrl(null)` の null 安全化。不正な `heartbeat_ttl` をデフォルトにフォールバック |
| Worker docs | `worker/README.md` を英語、`worker/README.ja.md` を日本語に分離 |

---

## 5. 考察

### 5.1 handoff が成功した理由

今回の検証では、source クライアントの UA / client hints / XSP / TLS target を一致させ、target クライアントも同じく一貫した identity で exchange しました。以前の失敗は、Chrome 142 トークンに対して Chrome 160 の UA / hints を使うなど、identity の不一致が原因だった可能性が高いです。

### 5.2 ターゲットセッションの扱い

`/auth/sessions` に Firefox / Edge / Discord iOS / Discord Android のセッションが追加されたことから、exchange 後のトークンはターゲットクライアントの identity で利用できる新しいセッションとして扱われていると考えられます。source token も検証範囲では失効しませんでした。

### 5.3 API の任意 UA / XSP 対応

- UA パーサーはカタログ 60 profile の UA をすべて解析でき、`applyUserAgentToProfile` で元の profile と完全に一致する round-trip を確認しました。
- Chrome 142 のようにカタログ外のバージョンでも、UA から version / hints / TLS target を再計算できます。
- XSP の任意フィールド上書きは、`encoded` / headers / IDENTIFY まで一貫して反映されます。
- Brave / Vivaldi / Chromium は UA だけではブランドを判別できないため、`profile` 明示が必要です。
- Desktop の release channel、iPad の OS version など、UA に現れない情報は `profile` 明示が必要です。
- 実 API で 981 チェック（60 profile 明示、27 派生、10 カスタム UA、XSP 上書き、拒否・エラー）を実行し、失敗 0 を確認しました。
- Python 版 `get_profile()` も web / desktop / mobile の UA・バージョン上書きで hints / TLS を再計算するよう修正しましたが、任意 UA から profile を自動導出する機能は Worker API 側のみです。

### 5.4 セキュリティと運用

- 公開 API は token / Cookie を受け取らない設計にしています。
- handoff はローカル CLI / Python API に限定し、公開 Worker には置いていません。
- Cloudflare エッジのボット判定が一部クライアントを 403 にするため、公開 API の利用者向けに「requests / curl / カスタム UA を使う」案内が必要です。
- 検証には使い捨てアカウントと明示許可が必要です。Discord の ToS / アカウント停止リスクは残ります。

---

## 6. 制限と未検証事項

1. **検証アカウント数**: 9 トークン（すべて Chrome 142 Windows UA 取得）。T1 は前回 `401`、追検証では `200` で、追検証時点では T1〜T9 すべて生存。
2. **時間範囲**: 単一トークンで最長 +40 秒（Desktop）。9 トークン検証では連鎖直後の REST と、その後の source token REST / Gateway を確認。追検証では Edge / Android の target / source の +20 秒 / +60 秒を確認したが、全 48 トークンのマトリクスは未取得。
3. **Gateway**: T2〜T9 の source token は 8/8 READY。連鎖先は T2 のみ検証し、Desktop / Firefox / iPhone が READY、Edge / Android は `op9`（INVALID_SESSION）。追検証の新規直接 handoff では Edge / Android とも READY に成功し、以前の `op9` は再現せず、原因は未確定。
4. **他クライアント**: 実トークンは Chrome 142 のみ。他ブラウザ / バージョン / Desktop channel / Phoenix の実トークン検証は未実施。
5. **エラー系**: 誤 key は 400、正しい key で後から exchange 可能。handoff token 再利用は `400 TOKEN_INVALID` ではなく `429`（`retry_after` 1.451秒、その後 3596.615秒）でした。IP 不一致、期限切れも未検証。
6. **レート制限**: `/auth/handoff/exchange` で `429` / `retry_after: 3595.758` 秒を観測。大規模検証は時間を空けて分割が必要。
7. **API の UA パーサー**: カタログ形式が対象。未知 UA は `profile` 付きの文字列上書きのみ。Brave / Vivaldi / Chromium は profile 明示が必要。
8. **Python の UA 対応**: `get_profile()` の上書きで hints / TLS は再計算されるが、profile を UA から自動導出する機能は Worker API のみ。
9. **公開 API のエッジ設定**: Python urllib 既定 UA が Cloudflare で 403（`error code: 1010`）になる事象あり。

---

## 7. 残課題と再検証計画

### 7.1 優先度高

1. **以前の Edge / Android Gateway `op9` の原因解明**
   - 追検証の新規直接 handoff では Edge / Android とも Gateway READY に成功し、以前の `op9` は再現しませんでした。
   - 原因は未確定。再発時は raw frame を取得して調査する。
2. **handoff token 再利用の仕様確認**
   - 追検証の再利用は `400 / TOKEN_INVALID` ではなく `429`（`retry_after` 1.451秒、その後 3596.615秒）でした。
   - タイミングや長時間レート制限解除後に `400 TOKEN_INVALID` になるかを確認する。
3. **連鎖マトリクス全体の +20 秒 / +60 秒安定性**
   - 追検証で Edge / Android の target / source は確認済み。8 アカウントすべての source + 5 ターゲット計 48 トークンは未取得。

### 7.2 優先度中

4. **他 UA / バージョンでの検証**
   - Chrome 142 以外の Chrome、Edge、Firefox、Safari、Desktop channel、Phoenix、Android / iOS 実トークン。
   - 隣接 Chrome バージョンの実ブラウザログイントークン（例: Chrome 148 → 149）と +10秒を超える長期安定性。
   - `mee.bar/api` の `user_agent` / `xsp` モードで生成した headers が実トークンで使えるか。
5. **エラー系**
   - IP 不一致（proxy）、期限切れ handoff token、key 形式不正、Content-Type 不正。
6. **Gateway の他ホップ**
   - Firefox / Edge / iPhone / Android の Gateway READY を複数アカウントで確認。
7. **レート制限の正確な範囲**
   - アカウント単位か IP 単位か、`/auth/handoff` と `/auth/handoff/exchange` で別か、`retry_after` の正確なリセット条件。

---

## 8. API 利用例

```bash
# プロファイル一覧
curl -s https://mee.bar/api/v1/profiles | jq

# Chrome Windows の identity
curl -s https://mee.bar/api/v1/identity/chrome-windows | jq

# 任意 UA から profile を導出（Chrome 142）
curl -s -X POST https://mee.bar/api/v1/identity \
  -H 'content-type: application/json' \
  -d '{
    "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
  }' | jq

# XSP 上書き
curl -s -X POST https://mee.bar/api/v1/identity/chrome-windows \
  -H 'content-type: application/json' \
  -d '{"xsp": {"custom_field": "value"}}' | jq

# セッション ID を固定して一貫 identity を再取得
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

返却された `headers` と `gateway.identify` には `Authorization` / `token` が含まれません。呼び出し側でローカルに付与してください。

---

## 9. セキュリティ / 倫理

- 本レポートおよびリポジトリにトークン、Cookie、ユーザー ID、セッション ID を保存していません。
- 検証は、この検証のために明示的に提供されたトークンに対してのみ実施しました。
- 公開 API は Discord token / Cookie を受け取りません。
- handoff はローカル CLI / Python API に限定し、公開 Worker には実装していません。
- Discord の ToS 上、selfbot / 自動化 / トークン移行にはアカウント停止リスクがあります。検証は使い捨てアカウントで行ってください。

---

## 10. Chrome バージョン差の検証（Chrome 148 → 149）

### 10.1 調査テーマ

Chrome 148 で取得したトークンを、Chrome 149 の identity で使う／ログインするとどうなるか。

### 10.2 公開情報の調査

- **[dolfies/discord.py-self#954](https://github.com/dolfies/discord.py-self/issues/954)**（2026-12-19 作成、2026-12-21 更新）: クライアント identity が発行元と一致しない場合のトークン失効を報告。Brave 159 トークンを Chrome 160 identity で使う例、Desktop トークンを Chrome web identity で使う例、Firefox トークンを Chrome として提示する例など。UA、`Sec-CH-UA`、XSP、Cookie、Gateway IDENTIFY、TLS を一致させることを推奨。
  - **aamiaa** のコメント（2026-12-19）は **API のみ**の検証として、XSP `browser` の変更はトークンを失効させ、XSP `os` と IP の同時変更も失効させた一方、User-Agent、`Sec-CH-UA`、`dcfduid` Cookie、launch signature、session ID、build number、**browser version** などの変更では失効しなかった（IP を同じステップで変えても）と報告。
- **[Demonic1594/better.py-self#39](https://github.com/Demonic1594/better.py-self/issues/39)**（2026-11-26）: Chrome 159 UA を `chrome152` TLS fingerprint で提示していたところ、READY の約3秒後にセッションが終了した事例を報告。提示バージョンを TLS プロファイルの上限に合わせると同じアカウントが数時間接続を維持した。著者は相関であり原因証明ではないと明記しつつ、UA/XSP/TLS のバージョン一貫性を強調。
- **[otnc/discord-join-requests#8](https://github.com/otnc/discord-join-requests/issues/8)**（2026-12-18）: 古い Chrome 131/build 349522 identity を Desktop identity と併用してトークンが失効した事例を記載。同スレッドでは Firefox トークンを Chrome 160 identity で使うと数秒で失効した報告もあり、REST/Gateway で同一 identity を使い、build/version を実行時取得することを推奨。
- **Chrome 148 と Chrome 149 を直接比較した公開報告は見つかりませんでした。** 完全一致のバージョン検索でも直接の検証結果は出ませんでした。
- 公開情報全体では、クロスクライアントや UA/TLS のバージョン乖離を警告する傾向がある一方、隣接する Chrome メジャーバージョン差に関する直接証拠は乏しく、API-only の報告に限られています。

### 10.3 提供トークンによる検証

- **トークン:** 以前の Chrome 142 Windows UA セット T1〜T9（4.5 参照）。検証開始時点で 9 個すべて REST `200`。トークンはメモリ内でのみ読み込み、出力・保存していません。
- **バックエンド:** profile の `tls_impersonate` を使う `curl_cffi`。カタログでは Chrome 142/143 が `chrome142`、Chrome 148/149 が `chrome146` に対応するため、148↔149 テストでは同一 TLS target を使い、UA / client hints / XSP のバージョンフィールドだけを分離して検証。
- **確認内容:** REST `GET /api/v9/users/@me`、Gateway HELLO op10 → IDENTIFY → READY、ミスマッチ後の exact Chrome 142 REST、+10秒後の再確認。148→149 では T3（Chrome 142 source）から Chrome 148 target へ新規 handoff token を作成し、そのトークンを Chrome 149 identity で使用。

| テスト | トークン | 使用 identity | REST | Gateway | 後の exact identity | +10秒 |
|---|---|---|---|---|---|---|
| T1 | Chrome 142 token | Chrome 143 | `200` | READY | `200`（Chrome 142） | `200` |
| T2 | Chrome 142 token | Chrome 149 | `200` | READY | `200`（Chrome 142） | `200` |
| T3 | handoff で作成した Chrome 148 token | Chrome 148 → Chrome 149 | `200` / `200` | READY / READY | `200`（Chrome 148） | `200`（148 / 149） |
| T4 | Chrome 142 token | XSP `browser_version` のみ 149 に変更 | `200` | READY | `200`（Chrome 142） | `200` |
| T5 | Chrome 142 token | UA/client hints 149、XSP `browser_version` 142 | `200` | READY | `200`（Chrome 142） | `200` |

- 検証後: T1〜T9 すべて REST `200`。T1、T2、T3 の source token は exact Chrome 142 identity で Gateway READY。
- T3 の source token は Chrome 142 → Chrome 148 → Chrome 149 検証後も REST `200`。

### 10.4 結果

- handoff で作成した **Chrome 148 token を一貫した Chrome 149 identity で使用してもトークンは失効しませんでした**。REST `200`、Gateway READY、ミスマッチ後および +10秒後の exact Chrome 148 identity も `200`、source の Chrome 142 token も `200` のまま。
- Chrome 142 token も Chrome 143 / Chrome 149 identity で REST `200` + Gateway READY となり、部分的なバージョン不一致（XSP の version のみ、UA/hints の version のみ）でも失効しませんでした。
- これは aamiaa の「browser version 単独では失効しない」という API-only の観測と整合し、今回の環境では Gateway READY と handoff 由来の Chrome 148 → Chrome 149 ケースにも拡張されました。
- ただしバージョン差が常に安全とは証明していません:
  - 今回の「Chrome 148 token」は実際の Chrome 148 ブラウザログインではなく handoff で作成したもの。
  - 各シナリオは 1 token / 1 アカウント、確認は +10秒まで。
  - Chrome 148 と 149 は同じ `chrome146` TLS target を使用しており、正確な Chrome 149 TLS profile ではない。
  - 公開報告ではクロスクライアント不一致や UA/TLS のバージョン乖離が失効と相関する例がある。
  - 保守的には、可能な限り正確なバージョンと TLS target を一致させ、クロスブラウザ/クロス OS や大きな UA/TLS バージョン乖離を避けるべきです。

### 10.5 Chrome 148 → 149 の答え

今回の検証では、Chrome 148 token を Chrome 149 identity で提示しても**動作し続けました**。REST `200`、Gateway READY、exact Chrome 148 identity も `200`、source session も生存。148 → 149 のバージョン変更単独による即時のトークン失効は観測されませんでした。

「ログイン」が実際の Chrome 148 ブラウザセッションで発行されたトークンを指す場合、その完全一致のシナリオは用意できず、handoff で作成した Chrome 148 token を使用しました。この結果は、検証した経路では Chrome メジャーバージョン1つ分の乖離が許容された証拠として扱い、普遍的な保証とはしないでください。

### 10.6 `impit` TLS 偽装での再検証

同じマトリクスを 2026-12-21 15:14〜15:15 (+0400) に `impit` TLS バックエンド（`create_tls_session(..., backend="impit")`、`handoff_identity(..., backend="impit")`）で再実行しました。

- **TLS フィンガープリント:** Chrome 142 の `impit` は HTTP/2 で JA4 `t13d1516h2_8daaf6152771_d8a2da3f94cd` を返し、`curl_cffi` の `chrome142` と一致しました。
- **ターゲット対応:** Chrome 142/143 は `chrome142` に対応。Chrome 148/149 はカタログ上 `tls_impersonate="chrome146"` ですが、`impit` には `chrome146` がなく、最近傍は `chrome142`（近傍は 142 と 151）です。そのため `impit` の Chrome 148/149 検証は `curl_cffi`（`chrome146`）より大きい TLS バージョン差になりました。
- **対象範囲:** REST と handoff は `impit` を使用。Gateway IDENTIFY は WebSocket クライアント経由のため、upgrade は `impit` の TLS スタックを使用していません。

| テスト | Token | 使用 identity | TLS target | REST | Gateway | exact identity 後 | +10秒 |
|---|---|---|---|---|---|---|---|
| T1 | Chrome 142 token | Chrome 143 | `chrome142` | `200` | READY | `200` (Chrome 142) + READY | `200` |
| T2 | Chrome 142 token | Chrome 149 | `chrome142` | `200` | READY | `200` (Chrome 142) + READY | `200` |
| T3 | handoff 作成 Chrome 148 token | Chrome 148 → Chrome 149 | `chrome142` | `200` / `200` | READY / READY | `200` (Chrome 148) | `200` (148/149) |
| T4 | Chrome 142 token | XSP `browser_version` のみ 149 | `chrome142` | `200` | READY | `200` (Chrome 142) + READY | `200` |
| T5 | Chrome 142 token | UA/client hints 149、XSP `browser_version` 142 | `chrome142` | `200` | READY | `200` (Chrome 142) + READY | `200` |

- T3 の handoff（Chrome 142 → Chrome 148）は `impit` で成功し、source T3 token も REST `200` のままでした。
- 検証後: T1〜T9 すべて exact Chrome 142 identity で REST `200`。
- **一時的な `op9`:** Chrome 149 接続後の exact Chrome 148 再 IDENTIFY で 1 回 Gateway `op9`（REST は `200`）を観測。T7 で同じ 142 → 149 → 142 を繰り返すと最後の exact IDENTIFY が `op9`、T8 の同順序は READY、T7 は 5 秒後の exact Chrome 142 再試行で READY かつ REST `200` でした。急速な再接続時の一時的な Gateway IDENTIFY/セッションの揺らぎと整合し、トークン失効ではありません。
- **結果:** `impit` TLS 偽装でも結果は変わりませんでした。handoff で作成した Chrome 148 token を Chrome 149 identity で使用しても REST `200` / Gateway READY、exact identity は +10秒後も `200`、T1〜T9 の source token もすべて生存しました。

---

## 11. トークン失効条件: 最小チェッカー vs XSP browser 不一致（2026-12-23）

### 11.1 調査テーマ

Chrome 159 macOS identity（`User-Agent` Chrome/159.0.0.0 macOS、`Sec-CH-UA` `"Google Chrome";v="159", "Not/A)Brand";v="8", "Chromium";v="159"`）で取得したトークンを、Chrome 131 Windows の最小トークンチェッカー（`Authorization`、`Accept`、`Accept-Language`、`User-Agent`、`X-Discord-Locale`、`X-Debug-Options`、`Content-Type` のみ。`X-Super-Properties`、Cookie、fingerprint、client hints、fetch metadata なし）で確認したところ、`200` が返りトークンは失効しませんでした。その条件を特定します。

### 11.2 方法

- **Source token:** ユーザー提供の Chrome 159 macOS トークン。Source token は一致する Chrome 159 macOS identity での health check と handoff 作成にのみ使用し、破壊的 probe には使用しませんでした。
- **Sacrificial token:** source token から handoff で作成した Chrome 159 macOS トークン（`Chrome 159 macOS → Chrome 159 macOS`）。破壊的 probe ごとに新しい handoff token を使用し、source token は一貫して REST `200` のままでした。
- **Health check:** 完全一致の Chrome 159 macOS identity（UA、`Sec-CH-UA`、XSP、TLS `chrome154`）で `GET /api/v9/users/@me` を probe 後 +0秒/+5秒/+20秒に実行。
- **REST probe:** source headers の1フィールドだけ変更、または最小チェッカー headers に任意の XSP を追加して `GET /api/v9/users/@me` を実行。
- **Gateway probe:** WebSocket `wss://gateway.discord.gg/?v=9&encoding=json` で HELLO op10 → IDENTIFY op2 → READY/close。upgrade headers は source のまま、IDENTIFY `properties` を変更。
- **IP 変更 probe:** 同じ Chrome 159 macOS identity と TLS `chrome154` を東京の SOCKS5 proxy（egress `37.19.205.178`）経由で送信。ローカルの egress は Durham, NC, US（`23.234.77.165`）。
- トークンは出力・リポジトリ保存せず、`~/.capy/work` に mode `600` で置き、調査後に削除しました。

### 11.3 結果

| Probe | Token | 結果 | Token health |
|---|---|---|---|
| 最小チェッカー（XSP なし） | Source | `200` | +5秒で `200` |
| UA のみ: Chrome 131 Windows | Handoff | `200` | +20秒で `200` |
| `Sec-CH-UA` のみ: Chrome 131 Windows | Handoff | `200` | +20秒で `200` |
| XSP `browser_version` のみ: `131.0.0.0` | Handoff | `200` | +20秒で `200` |
| XSP `os` のみ: `Windows` / `10` | Handoff | `200` | +20秒で `200` |
| XSP `client_build_number` のみ: `349522` | Handoff | `200` | +20秒で `200` |
| XSP launch ID / launch signature / heartbeat のみ | Handoff | `200` | +20秒で `200` |
| XSP `browser_user_agent` のみ: Chrome 131 Windows または Firefox UA | Handoff | `200` | +20秒で `200` |
| 完全一致の Chrome 131 Windows identity（UA、hints、XSP、TLS `chrome131`） | Handoff | `200` | +20秒で `200` |
| 完全一致の Chrome 131 Windows identity + 古い build `349522` | Handoff | `200` | +20秒で `200` |
| XSP `browser` 欠落（最小 headers） | Handoff | `200` | +20秒で `200` |
| XSP `browser` = `"Chrome"` 対照（最小 headers） | Handoff | `200` | +20秒で `200` |
| XSP `browser` = `"Firefox"`（完全 headers） | Handoff | `200` | +5秒で `401` |
| XSP `browser` = `"Firefox"`（最小 headers） | Handoff | `200` | +5秒で `401` |
| XSP `browser` = `"Firefox"`（Gateway IDENTIFY） | Handoff | READY | +0秒で `401` |
| XSP `browser` = `""`（最小 headers） | Handoff | `200` | +0秒で `401` |
| IP 変更のみ（東京 proxy、source XSP） | Handoff | `200` | +20秒で `200` |
| IP + XSP `os=Windows` を同時変更（東京 proxy、REST） | Handoff | `200` | +20秒で `200` |
| IP + XSP `os=Windows` を同時変更（東京 proxy、Gateway IDENTIFY） | Handoff | READY | +20秒で `200` |

- Source token は全 probe 後に REST `200` のままでした。
- 失効した handoff session は `/auth/sessions` から消え、source session は残りました。
- 東京 proxy 経由のリクエスト後も、`/auth/sessions` の handoff session の location は元の Raleigh, NC のままでした。

### 11.4 解釈

- 確認された binding field は `X-Super-Properties.browser`。異なる非空値はトークンを失効させ、空文字列も失効させます。`browser` フィールドが欠落している場合は無視されます。
- 失効は probe に対して非同期です。REST は `200` を返した後 +5秒までに `401`、Gateway IDENTIFY は READY を返した直後（+0秒）に `401` になります。
- UA、`Sec-CH-UA`、`browser_version`、`client_build_number`、launch ID、launch signature、heartbeat session ID、`browser_user_agent`、XSP `os` 単独、完全一致の Chrome 131 Windows identity（同一 browser・同一 IP）、IP 変更単独では、今回のテストで失効しませんでした。
- aamiaa の API-only 報告では「XSP `os` と IP アドレスを同じステップで変更すると失効する」とされていますが、handoff で作成したトークンでは再現しませんでした。東京 proxy 経由の REST と Gateway IDENTIFY は +20秒まで生存し、`/auth/sessions` に東京 IP は記録されませんでした。login で取得したトークンや別の session/IP シグナルが必要な可能性があり、未検証として扱います。
- ユーザーの最小チェッカーが生存したのは、`X-Super-Properties` を全く送らなかったためです。XSP に異なる `browser` を追加するチェッカーは `200` を返した後にトークンを失効させます。

### 11.5 プロジェクトへの組み込み

- `discord_identity/checker.py` を追加:
  - `checker_headers(token, user_agent=..., locale=...)` — 最小 header set（XSP/Cookie/fingerprint/hints/fetch metadata なし）
  - `check_token(token, ...)` — `GET /users/@me` を1回実行し、`TokenCheckResult`（`status`、`ok`、`user`、`error`、`code`、`retry_after`）を返す。トークンは返さない
  - `DEFAULT_CHECKER_USER_AGENT` — 観測されたチェッカーの Chrome 131 Windows UA
- CLI `check` を追加:
  - `python3 -m discord_identity check --token "$TOKEN" --confirm-live`
  - `--json`、`--user-agent`、`--locale`、`--timeout`。`--confirm-live` 必須、トークンは出力しない
- `tests/test_checker.py`（14 tests）を追加: 最小 header set、locale、トークン伏せ字、200/401/429/network error、リトライなし、CLI 挙動、全60 profile の XSP `browser` 非空
- README.md / README.ja.md、AGENTS.md、REPORT.md / REPORT.ja.md を更新。Python tests 68、Worker tests 89。

### 11.6 制限

- Source token 1件/1アカウント（Chrome 159 macOS）と handoff で作成した Chrome 159 macOS トークンのみ。login で取得した cross-browser/cross-OS トークンは未検証。
- 観測 window は +20秒。長期影響は未検証。
- IP 変更テストは公開 SOCKS5 proxy を使用し、`/auth/sessions` に proxy の location が記録されなかったため、サーバーが session IP 変更として扱っていない可能性があります。
- Source token は破壊的 probe に使用していません。XSP `browser` の結果は handoff token で確認したもので、login token も同様と期待されますが、失効させての確認はしていません。
- Brave/Edge/Firefox/Safari/Desktop の source token は利用できませんでした。これらの profile の `browser` 値はカタログテストで担保しており、実トークンでの失効テストは未実施です。

---

## 12. トークン失効条件と回避策の網羅調査（2026-12-23/24）

### 12.1 調査テーマ

セクション 11 で `X-Super-Properties.browser` が確認された失効トリガーであると分かった後、このフェーズでは次を調べました。

1. どのリクエスト field、header、endpoint、Gateway payload がトークンを失効させ、どれが安全か？
2. handoff、remote auth、one-time login、logout など、どのような回避策があり、その限界は何か？

### 12.2 方法

- **Source token:** ユーザー提供の Chrome 159 macOS トークン。一致する identity での health check と handoff 作成にのみ使用し、破壊的 probe には使用していません。
- **Sacrificial token:** handoff で作成した Chrome 159 macOS（`h1`–`h7`、`b1`–`b8`）、Chrome 131 Windows（`t_chrome131`）、Firefox macOS（`t_firefox_mac`）、Android（`t_android`）。破壊的 probe ごとに新しいトークンを使用し、source token は一貫して REST `200` のままでした。
- **Health check:** 一致する完全な identity で +0秒/+5秒/+20秒。安全確認には最小 header（XSP なし）を使用。
- **REST probe:** `GET /users/@me` で 1 field/header だけ変更、または最小 header + カスタム XSP。endpoint matrix は最小 header と XSP `{"browser":"Chrome"}` で実施。
- **Gateway probe:** `wss://gateway.discord.gg/?v=9&encoding=json`、HELLO op10 → IDENTIFY op2 → READY/close。mobile profile の binary zstd frame は decode して確認。
- **Handoff:** target profile で create/exchange し、`/auth/sessions` で target session を確認。logout は `POST /auth/logout`。
- **Remote auth:** WebSocket `wss://remote-auth-gateway.discord.gg/?v=2`、RSA-OAEP 2048 handshake、nonce proof、`pending_remote_init` fingerprint 確認、mobile `POST /users/@me/remote-auth` と `/finish`（または `/cancel`）、desktop の `pending_ticket` 復号。
- **One-time login / error contract:** 未認証の `POST /auth/one-time-login` と `POST /auth/handoff/exchange` に dummy/欠落 field を送信。
- トークンはリポジトリに出力・保存していません。`~/.capy/work` に mode `600` で保存し、調査後に削除しました。

### 12.3 結果

#### 12.3.1 XSP `browser` 値マトリクス（Chrome 159 macOS handoff token）

| XSP `browser` 値 | Probe | Token health | 結果 |
|---|---|---|---|
| `"Chrome"`（一致） | REST 200 | +0/+5/+20秒で 200 | 生存 |
| 欠落（`browser` key なし） | REST 200 | +0/+5/+20秒で 200 | 生存 |
| `""` | REST 200 | +0秒で 401 | 失効 |
| `"chrome"` | REST 200 | +0秒で 401 | 失効 |
| `"CHROME"` | REST 200 | +5秒で 401 | 失効 |
| `"ChRoMe"` | REST 200 | +5秒で 401 | 失効 |
| `"Chrome "`（末尾空白） | REST 200 | +5秒で 401 | 失効 |
| `" Chrome"`（先頭空白） | REST 200 | +5秒で 401 | 失効 |
| `"Chromium"` | REST 200 | +5秒で 401 | 失効 |
| `"Firefox"` | REST 200 | +5秒で 401 | 失効 |
| `"Google Chrome"` | REST 200 | +0秒で 401 | 失効 |
| `"Discord Client"` | REST 200 | +5秒で 401 | 失効 |
| `null` | REST 200 | +5秒で 401 | 失効 |
| `123` | REST 200 | +5秒以内に 401 | 失効 |
| `true` | REST 200 | +5秒以内に 401 | 失効 |
| 重複 key `{"browser":"Chrome","browser":"Firefox"}` | REST 200 | +0秒で 401 | 失効（最後の値が有効） |
| 重複 key `{"browser":"Firefox","browser":"Chrome"}` | REST 200 | +0/+5秒で 200 | 生存（最後の値が有効） |
| key の大文字小文字 `{"Browser":"Chrome"}` | REST 200 | +0/+5秒で 200 | 生存（`browser` 欠落として無視） |
| 余分な nested field | REST 200 | +0/+5秒で 200 | 生存 |

- 存在する `browser` 値が source browser 文字列と完全一致しない場合、トークンは失効します。大文字小文字と空白に敏感で、非文字列や `null` も失効させます。
- `browser` key の欠落は無視されます。壊れた XSP（不正 base64、不正 JSON、JSON array/string/null/number、plain JSON、padding なし、URL-safe base64、Unicode escape `\u0043hrome`）はすべて生存しました。サーバーは parse できない XSP を無視するようです。
- Probe 自体は 200 を返し、失効は非同期です（+0秒または +5秒で観測）。
- クロスブラウザ確認: Firefox macOS handoff token（source browser `"Firefox"`）は XSP `browser="Chrome"` で +0秒に失効し、Android handoff token（source browser `"Discord Android"`）も XSP `browser="Chrome"` で +0秒に失効し、Safari macOS handoff token（source browser `"Safari"`）は XSP `browser="Chrome"` で +5秒に失効し、Desktop Windows handoff token（source browser `"Discord Client"`）は XSP `browser="Chrome"` で +5秒に失効しました（元の issue #954 のシナリオ）。ルールは web/desktop/mobile token で対称です。

#### 12.3.2 その他の XSP field と完全 identity

| Probe | Token health | 結果 |
|---|---|---|
| `browser="Chrome"` 以外の全 XSP field を不一致/不正にした最大不一致（REST） | +0/+5/+20秒で 200 | 生存 |
| `browser="Chrome"` 以外の全 XSP field を不一致/不正にした最大不一致（Gateway IDENTIFY） | READY、+0/+5/+20秒で 200 | 生存 |
| 最小 XSP `{"browser":"Chrome"}` | +0/+5/+20秒で 200 | 生存 |
| 最小 XSP `{}` | +0/+5/+20秒で 200 | 生存 |
| 最小 XSP `{"browser":"Chrome","os":"Windows"}` | +0/+5/+20秒で 200 | 生存 |
| 最小 XSP `{"browser":"Chrome","os":"Windows","browser_version":"131.0.0.0","client_build_number":349522}` | +0/+5/+20秒で 200 | 生存 |
| Firefox macOS の完全 identity で XSP `browser` のみ `"Chrome"` に強制 | +0/+5/+20秒で 200 | 生存 |
| XSP `browser_version` のみ `131.0.0.0` | +20秒で 200 | 生存 |
| XSP `os` のみ `Windows` / `10` | +20秒で 200 | 生存 |
| XSP `client_build_number` のみ `349522` | +20秒で 200 | 生存 |
| XSP launch ID / launch signature / heartbeat のみ | +20秒で 200 | 生存 |
| XSP `browser_user_agent` のみ Chrome 131 Windows または Firefox UA | +20秒で 200 | 生存 |
| 完全一致の Chrome 131 Windows identity（UA、hints、XSP、TLS `chrome131`） | +20秒で 200 | 生存 |
| 古い build `349522` の Chrome 131 Windows identity | +20秒で 200 | 生存 |

- 重要なのは `browser` のみです。その他の XSP field、UA、`Sec-CH-UA`、browser version、build number、launch ID/signature、heartbeat session ID、`browser_user_agent` は不一致でもトークンを失効させません。

#### 12.3.2.1 ハイブリッド identity テスト（Firefox UA + XSP `browser="Chrome"`）

`get_profile("firefox-macos", browser="Chrome")` で handoff target を作成しました（Firefox 162 macOS UA、`Sec-CH-UA` なし、XSP `browser="Chrome"`、XSP `os="Mac OS X"`）。Exchange は成功（200）し、得られたトークンをテストしました。

| Probe | 結果 | Token health |
|---|---|---|
| ハイブリッド identity（Firefox UA + XSP `browser="Chrome"`） | REST 200 | +0/+5秒で 200 |
| `/auth/sessions` 最新 `client_info` | `os=Mac OS X, platform=Chrome` | — |
| ハイブリッド identity で Gateway READY | READY | +0/+5秒で 200 |
| 最小 header + XSP `browser="Chrome"` | REST 200 | +0/+5秒で 200 |
| 最小 header + XSP `{}`（`browser` 欠落） | REST 200 | +0/+5秒で 200 |
| 完全な Chrome macOS identity（Chrome UA + XSP `browser="Chrome"`） | REST 200 | +0/+5秒で 200 |
| 完全な Firefox identity（Firefox UA + XSP `browser="Firefox"`） | REST 200 | +5秒で 401 |

- UA が Firefox でも session platform は `Chrome` と記録されました。トークンは UA ではなく XSP `browser` 文字列に紐づいています。Firefox UA + XSP `browser="Chrome"` は生存し、XSP `browser` だけを `"Firefox"` に変えると +5秒で失効しました。
- バインド field は `X-Super-Properties.browser` であり、UA はバインド field ではないことを確認しました。ただし coherence と anti-abuse の安全性のため、完全な profile を一致させることを引き続き推奨します。

#### 12.3.3 最小 header と UA マトリクス

最小 header = `Authorization`、`Accept`、`Accept-Language`、`User-Agent`、`X-Discord-Locale`、`X-Debug-Options`、`Content-Type`。`X-Super-Properties`、Cookie、fingerprint、client hints、fetch metadata は含みません。

| UA | Probe | Token health | 結果 |
|---|---|---|---|
| Chrome 159 macOS（source） | 200 | +0/+5秒で 200 | 生存 |
| Chrome 131 Windows | 200 | +0/+5秒で 200 | 生存 |
| Chrome 160 Windows | 200 | +0/+5秒で 200 | 生存 |
| Chrome 159 Linux | 200 | +0/+5秒で 200 | 生存 |
| Chrome Android | 200 | +0/+5秒で 200 | 生存 |
| Firefox macOS / Windows / Android | 200 | +0/+5秒で 200 | 生存 |
| Safari macOS / iOS | 200 | +0/+5秒で 200 | 生存 |
| Edge Windows / Android | 200 | +0/+5秒で 200 | 生存 |
| Brave Windows | 200 | +0/+5秒で 200 | 生存 |
| Opera Windows | 200 | +0/+5秒で 200 | 生存 |
| Vivaldi Windows | 200 | +0/+5秒で 200 | 生存 |
| Samsung Internet Android | 200 | +0/+5秒で 200 | 生存 |
| Chrome iOS / Firefox iOS | 200 | +0/+5秒で 200 | 生存 |
| Discord Desktop Windows / macOS | 200 | +0/+5秒で 200 | 生存 |
| Discord Phoenix Windows | 200 | +0/+5秒で 200 | 生存 |
| Discord Android / iOS | 200 | +0/+5秒で 200 | 生存 |
| curl | 200 | +0/+5秒で 200 | 生存 |
| Python-urllib | 403（Cloudflare edge） | +0/+5秒で 200 | トークンは生存 |
| 空 UA | 200 | +0/+5秒で 200 | 生存 |

- XSP なしの場合、どの UA でもトークンは生存します。Python-urllib の UA は Cloudflare に 403 で拒否されましたが、トークンは失効しませんでした。

#### 12.3.4 Gateway IDENTIFY と upgrade header

| Probe | Gateway 結果 | Token health | 結果 |
|---|---|---|---|
| 完全な source IDENTIFY（control） | READY | +0/+5秒で 200 | 生存 |
| `properties={"browser":"Chrome"}` | READY | +0/+5秒で 200 | 生存 |
| `properties={}` | READY | +0/+5秒で 200 | 生存 |
| `properties` 欠落 | op9 INVALID_SESSION | +0/+5秒で 200 | 生存 |
| `properties={"browser":"Chrome","os":"Windows"}` | READY | +0/+5秒で 200 | 生存 |
| `properties={"browser":"Chrome","os":"Windows","browser_version":"131.0.0.0","client_build_number":349522}` | READY | +0/+5秒で 200 | 生存 |
| `properties={"browser":"Chrome","os":"Android"}` / `"iOS"` / `"Linux"` | READY | +0/+5秒で 200 | 生存 |
| `properties={"browser":"Chrome"}` で `client_state` / `qos_token` / `presence` なし、またはすべてなし | READY | +0/+5秒で 200 | 生存 |
| `capabilities=0` | READY | +0/+5秒で 200 | 生存 |
| `compress=false` | READY | +0/+5秒で 200 | 生存 |
| `client_state={}` / `client_state={"guild_versions":{}}` | READY | +0/+5秒で 200 | 生存 |
| token のみの payload `{"op":2,"d":{"token":...,"properties":{"browser":"Chrome"}}}` | READY | +0/+5秒で 200 | 生存 |
| token のみ + `compress=false` / `capabilities` / `presence` / `qos_token` / `client_state` / すべて | READY | +0/+5秒で 200 | 生存 |
| `properties={"browser":"chrome"}`（小文字） | READY | +0秒で 401 | 失効 |
| Gateway upgrade header: Firefox UA/no hints、Chrome 131 Windows UA、UA なし、Origin なし、hints なし、Accept-Language なし、Origin のみ（すべて `properties={}`） | READY | +0/+5秒で 200 | 生存 |
| Gateway IDENTIFY で `browser` 欠落 | READY | +0/+5秒で 200 | 生存 |

- Gateway IDENTIFY も同じ `properties.browser` ルールです。その他の IDENTIFY field と upgrade header はトークン生存には必須ではありません。`properties` 欠落は op9 INVALID_SESSION を返しますが、トークンは失効しません。

#### 12.3.5 REST endpoint、header、auth variant

- 最小 header（XSP なし）と XSP `{"browser":"Chrome"}` の両方で 200 を返した endpoint: `/users/@me`、`/users/@me/guilds`、`/users/@me/settings`、`/auth/sessions`、`/users/@me/connections`、`/users/@me/relationships`、`/users/@me/channels`、`/users/@me/affinities/guilds`、`/users/@me/consent`、`/users/@me/library`、`/users/@me/notes`。`/users/@me/applications` は 404。トークンはすべて生存。
- 生存した header variant: 不正な `X-Fingerprint`、不正な `Cookie`、不正な `X-Installation-ID`、不正な timezone、locale `ja`、`Origin`/`Referer` example.com、`Sec-Fetch-Site: cross-site`、不正な `X-Debug-Options`、不正な `X-Context-Properties`、不正な `X-Routing-Key`、不正な `X-Discord-TC`、`X-Failed-Requests`、`Content-Type: text/plain`、`Accept: application/json`、`Accept-Encoding: identity`。
- Auth variant: `Authorization: Bot <token>` → 401 でトークン生存、`Authorization: Bearer <token>` → 401 でトークン生存、末尾空白 → 200 でトークン生存、`Authorization` 欠落 → 401 でトークン生存。

#### 12.3.6 Handoff target と contract

| Target | Create | Exchange | REST | Gateway | Session `client_info` | Logout |
|---|---|---|---|---|---|---|
| `chrome-windows`（Chrome 131 Windows） | 200 | 200 | 200 | READY | os=Windows, platform=Chrome, location=Raleigh | 204、その後 token 401、source 200 |
| `discord-android` | 200 | 200 | 200 | READY（zstd binary decode） | os=Android, platform=Discord Android, location=Raleigh | 未実施（mismatch test に使用） |
| `firefox-macos` | 200 | 200 | 200 | READY | os=Mac OS X, platform=Firefox, location=Dubai | 未実施（mismatch test に使用） |
| `safari-macos` | 200 | 200 | 200 | READY | os=Mac OS X, platform=Safari, location=Dubai | 未実施（mismatch test に使用） |
| `discord-desktop-stable-windows` | 200 | 200 | 200 | READY | os=Windows, platform=Discord Client, location=Dubai | 未実施（mismatch test に使用） |
| `discord-phoenix-stable-windows` | 200 | 200 | 200 | READY | os=Windows, platform=Discord Client, location=Raleigh | 未実施（mismatch test に使用） |
| `edge-windows` | 200 | 200 | 200 | READY | os=Windows, platform=Edge, location=Raleigh | 未実施（mismatch test に使用） |
| `chrome-android` | 200 | 200 | 200 | READY | os=Android, platform=Android Chrome, location=Raleigh | 未実施（mismatch test に使用） |
| `discord-ios` | 200 | 200 | 200 | READY | os=iOS, platform=Discord iOS, location=Raleigh | 未実施（mismatch test に使用） |
| `brave-windows` | 200 | 200 | 200 | READY | os=Windows, platform=Chrome, location=Raleigh | 未実施（mismatch test に使用） |
| `opera-windows` | 200 | 200 | 200 | READY | os=Windows, platform=Opera, location=Raleigh | 未実施（mismatch test に使用） |
| `samsung-internet-android` | 200 | 200 | 200 | READY | os=Android, platform=Android Chrome, location=Raleigh | 未実施（mismatch test に使用） |
| `firefox-android` | 200 | 200 | 200 | READY | os=Android, platform=Android Firefox, location=Raleigh | 未実施（mismatch test に使用） |
| `safari-ios` | 200 | 200 | 200 | READY | os=iOS, platform=Mobile Safari, location=Raleigh | 未実施（mismatch test に使用） |

- 最小 header（XSP なし）での handoff create は 200 で成功しました。Create に XSP は不要です。
- Handoff exchange は `Content-Type: application/json` が必要です。Content-Type の欠落/不一致 → 400 code 50035 `CONTENT_TYPE_INVALID`、field 欠落 → 400 code 50035 `BASE_TYPE_REQUIRED`、不正 token → 400 code 50035 `TOKEN_INVALID`。Exchange は `Authorization` header を無視します。
- Handoff token は single-use、IP bound、短命です。20:59:23Z と 21:13:39Z に作成した token は 20:59:56Z（33秒後）と 21:13:54Z（15秒後）に `TOKEN_EXPIRED` を返しました。Exchange 直前に新しい handoff token を作成してください。Create は短い rate limit（連続実行で `retry_after` 0.3秒）、exchange は Discord の shared resource による rate limit（`429` code `40062`、`retry_after` 5.0 だが cooldown は数分続くことがある）を受けます。
- Android token: XSP `browser="Discord Android"` 一致で生存、`browser` 欠落で生存、完全 Android identity で生存。Android → Chrome handoff create は成功、exchange は 429。
- Firefox token: XSP `browser="Firefox"` 一致で生存、`browser` 欠落で生存、完全 Firefox identity で生存、XSP `browser="Chrome"` で +0秒に失効。Firefox → Chrome handoff create は成功、exchange は 429。
- Safari token: XSP `browser="Safari"` 一致で生存、`browser` 欠落で生存、完全 Safari identity で生存、XSP `browser="Chrome"` で +5秒に失効。
- Desktop Windows token: XSP `browser="Discord Client"` 一致で生存、`browser` 欠落で生存、完全 Desktop identity で生存、XSP `browser="Chrome"` で +5秒に失効（元の issue #954 のシナリオ）。
- Phoenix Windows token: XSP `browser="Discord Client"` 一致で生存、`browser` 欠落で生存、`browser_user_agent` 変更で生存、XSP `browser="Chrome"` で +5秒に失効。
- Edge Windows token: XSP `browser="Edge"` 一致で生存、`browser` 欠落で生存、`browser_user_agent` 変更で生存、XSP `browser="Chrome"` で +5秒に失効。
- Chrome Android token: XSP `browser="Android Chrome"` 一致で生存、`browser` 欠落で生存、`browser_user_agent` 変更で生存、XSP `browser="Chrome"` で +0秒に失効。
- Discord iOS token: XSP `browser="Discord iOS"` 一致で生存、`browser` 欠落で生存、`browser_user_agent` 変更で生存、XSP `browser="Chrome"` で +5秒に失効。
- Brave Windows token: XSP `browser="Chrome"` 一致で生存、`browser` 欠落で生存、`browser_user_agent` 変更で生存、XSP `browser="Firefox"` で +20秒に失効。
- Opera Windows token: XSP `browser="Opera"` 一致で生存、`browser` 欠落で生存、`browser_user_agent` 変更で生存、XSP `browser="Chrome"` で +5秒に失効。
- Samsung Internet Android token: XSP `browser="Android Chrome"` 一致で生存、`browser` 欠落で生存、`browser_user_agent` 変更で生存、XSP `browser="Chrome"` で +0秒に失効。
- Firefox Android token: XSP `browser="Android Firefox"` 一致で生存、`browser` 欠落で生存、`browser_user_agent` 変更で生存、XSP `browser="Chrome"` で +0秒に失効。
- Safari iOS token: XSP `browser="Mobile Safari"` 一致で生存、`browser` 欠落で生存、`browser_user_agent` 変更で生存、XSP `browser="Chrome"` で +0秒に失効。
- 以前の Chrome 142 chain（セクション 4.4）: Chrome 142 → Desktop → Firefox → Edge → iPhone → Android はすべて成功し、各 token は +20秒で REST 200。

#### 12.3.7 Remote auth、one-time login、logout

- **Remote auth:** WebSocket handshake、nonce proof、`pending_remote_init` fingerprint 確認、mobile `POST /users/@me/remote-auth`（200）、`pending_ticket` 復号、`POST /users/@me/remote-auth/cancel`（204、desktop は `cancel` を受信）はすべて動作しました。`POST /users/@me/remote-auth/finish` は Chrome 159 macOS source token と Android handoff token の両方で `401` code `60003` "Two factor is required for this operation"、`mfa.methods=[{"type":"password"}]` を返しました。
  - アカウントのパスワード（このテストにのみ使用し、リポジトリには保存していません）で `POST /mfa/finish` に `{"ticket": <mfa.ticket>, "mfa_type": "password", "data": <password>}` を送ると `200` で MFA JWT（`token`、長さ 306）が返り、`__Secure-recent_mfa`、`__dcfduid`、`__sdcfduid`、`_cfuvid` cookie が設定されました。
  - `X-Discord-MFA-Authorization: <MFA JWT>` を付けて `POST /users/@me/remote-auth/finish` を再試行すると `204` になり、desktop は ticket 付きの `pending_login` を受信しました。
  - その ticket で `POST /users/@me/remote-auth/login` を呼ぶと `400` で `captcha_key: ["captcha-required"]`、`captcha_service: "hcaptcha"`、`captcha_sitekey`、`captcha_session_id`、`captcha_rqdata`、`captcha_rqtoken` が返りました。Desktop/Chrome の両 identity、MFA cookie/header の有無にかかわらず同じ `400` captcha 応答でした。Remote auth は最終 ticket exchange で hCaptcha にブロックされ、パスワードだけでは captcha を解かずにトークンを発行できません。
  - **NoneCap による hCaptcha 解決:** NoneCap（`hcaptcha` / `hcaptcha_enterprise`）は live challenge に対して `P1_` token、solver UA、`resp_key` を返しましたが、Discord は token を受け入れませんでした。
    - Solver UA != client UA → retry は `400` で新しい captcha challenge（`captcha_key: ["captcha-required"]`、新しい `captcha_sitekey`/`captcha_session_id`/`captcha_rqdata`/`captcha_rqtoken`）を返し、ticket はその retry では有効なままでした。
    - Solver UA == client UA → retry は `404` code `20042` `Invalid remote authentication ticket` を返し、ticket は無効化されました。
    - 同じ ticket で2回目の captcha 試行に失敗すると `404` code `20042` になりました。
    - MFA path（`401` 60003 → `/mfa/finish` → `X-Discord-MFA-Authorization` 付き `204`）を完了した flow では、最初の captcha retry まで ticket が有効でした。一方、前の flow で source identity が `__Secure-recent_mfa` を取得した後に `remote-auth/finish` が MFA challenge なしで `204` を返した flow では、captcha retry が `404` になりました。
    - Ticket は remote-auth WebSocket/desktop 側の IP にバインドされています。login request だけを proxy し WebSocket を proxy しないと `404`、WebSocket と login の両方を proxy すると ticket は有効なまま（`400` 新しい captcha）でした。
    - NoneCap の `hcaptcha_enterprise` solve は安定した proxy exit IP が必要で、Discord は solve IP に token をバインドします。共有 residential proxy/tunnel（solve と submit が同じ exit IP）でも `400` 新しい captcha または `404` になり、拒否された token の後は NoneCap が `proxy_session_refused` warning を返しました。
    - 新規 ticket、MFA、最小 header / フル XSP、Desktop Linux/Chrome/Desktop Windows identity、`hcaptcha`/`hcaptcha_enterprise`、`https://discord.com/` で試しましたが、Discord が受け入れる captcha solution なしでは remote auth で token を発行できませんでした。
  - `POST /auth/sessions/logout` に dummy session hash を送ると `401` code `60003`、`/mfa/finish` は `200`、MFA header 付きで再試行すると `500` code `0`（不正 hash）になりました。実 handoff session hash（`GET /auth/sessions` の `id_hash`）では同じ flow が `204` を返し、handoff token は `401`、source token は `200` のまま、対象 session は `/auth/sessions` から消えました（9 → 8 sessions）。
- **One-time login:** `POST /auth/one-time-login` に dummy/空/数値 ticket を送ると 400 code `20049` "Invalid one time login ticket"、ticket 欠落/null は 400 code `50035` `BASE_TYPE_REQUIRED`。有効な ticket は MFA なしアカウントの email forgot-password flow から得られるもので、email access なしでは利用できません。
- **Logout:** handoff token で `POST /auth/logout` → 204、その token は 401 になり、source token は 200 のまま。`POST /auth/sessions/logout` → 401 code `60003` "Two factor is required for this operation"（password method）。パスワードを使うと `/mfa/finish` は 200 になり MFA header でリクエストを elevation できます。dummy session hash では 500 でしたが、実 handoff session hash では 204 を返し、handoff token は 401、source token は 200 のまま、対象 session は `/auth/sessions` から削除されました。

### 12.4 解釈

- この調査で確認されたトークン失効トリガーは、存在する `X-Super-Properties.browser` 値がトークンの source browser 文字列と完全一致しない場合のみです。大文字小文字と空白に敏感で、`""`、非文字列、`null` は失効させます。`browser` key の欠落は無視され、壊れた XSP も無視されます。
- バインドは UA ではなく XSP `browser` 文字列です。Firefox UA + XSP `browser="Chrome"` は生存し `platform=Chrome` と記録され、XSP `browser` だけを `"Firefox"` に変えると +5秒で失効しました。ただし coherence と anti-abuse の安全性のため、完全な profile を一致させることを引き続き推奨します。
- その他テストしたもの — UA、`Sec-CH-UA`、`browser_version`、`client_build_number`、launch ID/signature、heartbeat session ID、`browser_user_agent`、XSP `os`、IP 変更、Cookie、fingerprint、installation ID、timezone、locale、fetch metadata、debug/context/routing header、content-type/accept/accept-encoding、auth scheme variant、壊れた XSP、重複 key（最後が有効）、key の大文字小文字 — はトークンを失効させませんでした。
- Gateway IDENTIFY も同じルールです。`properties.browser` のみが重要で、その他の IDENTIFY field と upgrade header はトークン生存には必須ではありません。`properties` 欠落は op9 INVALID_SESSION を返しますが失効させません。
- XSP なしの最小 header はどの UA でも安全です。これが `checker_headers()` / `check_token()` の根拠です。
- Handoff が主な回避策です。Create は source token で（最小 header でも）動作し、target identity で exchange すると target の XSP `browser` に紐づいたトークンが発行されます。Target session は `/auth/sessions` に target の OS/platform で表示されます。Handoff token は single-use、IP bound、短命（15秒/33秒で `TOKEN_EXPIRED` を観測。exchange 直前に新規作成）で、exchange は shared resource（`40062`）により rate limit されます。
- Remote auth はこのアカウントではパスワードなしの回避策になりません。Finish はアカウントのパスワード（`60003`）を要求します。パスワードを使うと `/mfa/finish` と `remote-auth/finish` は成功（204）しますが、最後の `POST /users/@me/remote-auth/login` は hCaptcha（`400 captcha-required`）を要求します。NoneCap で challenge は解けましたが Discord は token を拒否し（solver UA 不一致 → `400` 新しい captcha、solver UA 一致 → `404` `20042` invalid ticket）、実用上 remote auth はブロックされたままです。One-time login は email ticket が必要です。`/auth/sessions/logout` もパスワードが必要です（MFA elevation は動作し、実 handoff session hash では 204 を返してその session の token のみを失効させます）。`POST /auth/logout` は使用したトークンのみを失効させます。
- トークン生存は検知されないことと同じではありません。XSP なしの最小 header は anti-abuse システムから credential replay に見える可能性があり、handoff target session は `/auth/sessions` に表示されます。この結果はトークン失効に関するもので、アカウントレベルの enforcement を保証するものではありません。

### 12.5 プロジェクトへの組み込み

- `discord_identity/checker.py` と CLI `check`（セクション 11）が最小安全チェックを実装しています。
- `create_handoff_token()` に `minimal_headers=True`、`handoff_identity()` に `source_minimal_headers=True` を追加しました。Create request は `checker_headers()`（`X-Super-Properties`、Cookie、fingerprint、client hints、fetch metadata なし）を使い、identity は TLS にのみ使用します。CLI `handoff create|flow` に `--minimal-headers` を追加しました。
- `tests/test_handoff.py` に最小 header set と CLI flag のテストを追加しました。Python tests は 70（Worker 89）です。
- このセクションと README/AGENTS の更新で、完全な条件マトリクス、handoff contract、remote auth/one-time login の限界、rate limit 挙動を文書化しました。

### 12.6 制限

- Source token 1件/1アカウント（Chrome 159 macOS）と handoff token のみ。login で取得した cross-browser/cross-OS トークンは未検証。
- Handoff exchange は Discord の shared resource（`40062`）により長く rate limit されました。最初のフェーズで完全に検証できた target は Chrome 131 Windows、Firefox macOS、Safari macOS、Desktop Windows、Android です。その後 cooldown が明けてから、Phoenix stable/development Windows、Desktop macOS、Edge Windows、Chrome Android、Discord iOS、Brave Windows、Opera Windows、Samsung Internet Android、Firefox Android、Safari iOS も完全に検証しました。以前の Chrome 142 chain（セクション 4.4）では Desktop、Firefox、Edge、iPhone、Android target を検証済みです。
- Remote auth finish のテストは Chrome 159 macOS source token と Android handoff token で行い、どちらもアカウントのパスワードを要求しました。パスワードを使うと `/mfa/finish` と `remote-auth/finish` は成功（204）しましたが、最後の `remote-auth/login` は Desktop/Chrome の両 identity、MFA cookie/header の有無にかかわらず hCaptcha（`400 captcha-required`）でブロックされました。NoneCap で hCaptcha を解く試みも行いましたが、Discord は token を受け入れませんでした（詳細は 12.3.7）。login で取得した mobile token では異なる可能性がありますが、入手できませんでした。
- Handoff token の失効は 15秒と 33秒で観測しましたが、exchange が rate limit されていたため正確な TTL は未測定です。
- Source token は破壊的 probe に使用していません。XSP `browser` の結果は handoff token で確認したもので、login token も同様と期待されますが、失効させての確認はしていません。
- Anti-abuse/アカウントレベルの enforcement は未検証で、測定したのはトークンの有効性のみです。

---

## 付録 A: API レスポンス主要フィールド

| Field | 内容 |
|---|---|
| `profile` | 実効 profile（UA 導出後）の説明 |
| `identity` | locale、timezone、app_state、launch ID、launch signature、heartbeat session ID、device vendor ID、installation ID、fingerprint、initialization timestamp |
| `properties` | X-Super-Properties オブジェクト（XSP 上書き反映後） |
| `encoded` | base64 エンコードされた XSP |
| `headers` | REST headers（`Authorization` / `Cookie` なし） |
| `gateway.url` | Gateway URL |
| `gateway.headers` | Gateway upgrade headers |
| `gateway.identify` | IDENTIFY payload（`d.token` なし） |
| `gateway.qos_heartbeat` | OP40 QoS heartbeat payload |
| `gateway.time_spent` | OP41 time-spent payload |
| `tls_impersonate` | TLS impersonation target |
| `tls` | Per-backend TLS impersonation targets, recommended backend/target, and priority |
| `metadata` | token-free 状態、profile_source、override 状態 |

## 付録 B: 主なエラーコード

| Status | Error | 意味 |
|---|---|---|
| 400 | `tokens_not_accepted` | token / Cookie 系フィールドが渡された |
| 400 | `profile_required` | profile も user_agent もない |
| 400 | `invalid_option` | オプション / XSP が不正 |
| 400 | `invalid_json` | POST body が JSON でない |
| 400 | `USER_AGENT_MISMATCH` | profile と user_agent が一致しない |
| 400 | `UNSUPPORTED_USER_AGENT` | UA から profile を導出できない |
| 404 | `PROFILE_NOT_FOUND` | 不明な profile |
| 405 | `method_not_allowed` | 未対応 method |
| 413 | `body_too_large` | POST body が大きすぎる |

## 付録 C: プロファイル分類

| Kind | 数 | 例 |
|---|---:|---|
| web | 30 | chrome-windows、brave-windows、edge-windows、firefox-windows、safari-macos、safari-ios、samsung-internet-android、chrome-ios、firefox-ios |
| desktop | 24 | discord-desktop-{stable,ptb,canary,development}-{windows,macos,linux}、discord-phoenix-* |
| mobile_app | 6 | discord-android、discord-android-beta、discord-android-canary、discord-android-samsung、discord-ios、discord-ipad |
| 合計 | 60 | |

---

## 変更履歴

- 2026-12-21: 初版。未認証 API 契約、Chrome 142 実トークン handoff、連鎖 handoff、API 任意 UA / XSP 対応、テスト結果を記載。
- 2026-12-21: 9 トークン追加検証を追記。T1 は 401、T2〜T9 の 8 アカウントで same-profile / 5 ホップ連鎖 handoff 成功、source Gateway READY 8/8、T2 連鎖先 Gateway の Edge / Android op9、誤 key とレート制限（retry_after 3595.758 秒）を記載。
- 2026-12-21: 任意 UA / XSP の実 API 検証（981 チェック、失敗 0）と潜在バグ修正（Python `get_profile` 上書き、Worker XSP 同期・validation・QoS/gatewayUrl ガード）、テスト数（Python 39 / Worker 87）を追記。
- 2026-12-21: レート制限解除後の追検証を追記。T1〜T9 REST 200、Edge / Android の新規直接 handoff が両方 Gateway READY、Edge / Android の +20秒/+60秒安定性成功、handoff token 再利用は 400 `TOKEN_INVALID` ではなく 429（`retry_after` 1.451秒、その後 3596.615秒）。
- 2026-12-21: 複数 TLS 偽装バックエンドを追加。対応 profile では `auto` が `impit` を優先し、`curl_cffi`、`primp`、`rnet`、`wreq`、`tls_client` を選択可能に。handoff、seeding、apex、science submit、bootstrap、CLI に統合。全 6 バックエンドが HTTP/2 に成功し、Chrome 142 は同一 JA4 に一致。Python テストは 54 件。
- 2026-12-21: 公開 API を `/api` 配下に移動し、`/` に docs 風ランディングページを追加。旧 `/v1/*` は `308` で `/api/v1/*` にリダイレクト。
- 2026-12-21: Chrome バージョン差の調査（Chrome 148 → 149）を追記。公開情報の調査、提供トークンによる Chrome 142→143/149、handoff で作成した Chrome 148→149、部分的な XSP/UA バージョン不一致の検証を実施し、すべて REST 200 / Gateway READY、exact identity も +10秒後まで 200。
- 2026-12-21: 公開 API に TLS 偽装メタデータを追加（`/api/v1/tls/:profile` および identity / properties / profile 詳細レスポンスの `tls`）。バックエンド別ターゲットと推奨バックエンドを返す。Cloudflare Workers は自身の TLS fingerprint を変更できないため、ローカル Python の `create_tls_session()` 用ターゲットを提供する。
- 2026-12-21: Chrome バージョン差マトリクスを `impit` TLS 偽装で再検証。REST 200、Gateway READY、exact identity は +10秒後も 200、T1〜T9 すべて生存。Chrome 148/149 は `impit` では `chrome142` に対応（`chrome146` なし）。急速な再 IDENTIFY で一時的な Gateway `op9` を観測したが再試行で解消。
- 2026-12-21: 公開 API とランディングページに全 OS/プラットフォーム対応を追加。`/api/v1/platforms`、`/api/v1/platforms/:platform`（Windows 15、macOS 16、Linux 15、Android 9、iOS 5、計 60）、platform alias（`mac`/`osx`/`darwin`/`win`/`iphone`/`ipad`）、`/api/v1/profiles` の `facets` とフィルタ検証、`/api` の OS 別サンプル、`https://mee.bar/` の `Platforms & OS` セレクタと動的 OS 別 profile ブラウザを実装。Worker テストは 89 件。Worker version `4b2955aa-6cfa-466d-b315-706d19003301` をデプロイ。実 API 検証では全 60 profile × identity/properties/tls = 180 リクエスト失敗 0、全 platform エンドポイント/alias/フィルタ/エラーと Windows/macOS/Linux/Android/iOS の UA 導出が成功。ヘッドレス Chrome で 5 つの OS タブが正しい件数（15/16/15/9/5）を描画し、コンソールエラー 0 を確認。
- 2026-12-23: トークン失効条件の調査（セクション11）を追加。Chrome 159 macOS トークンは `X-Super-Properties` なしの最小 Chrome 131 Windows チェッカーで生存。handoff token を使った対照実験では、XSP `browser` の不一致（`""` を含む）が数秒以内に失効させ（REST は 200 を返した後、Gateway IDENTIFY は READY を返した直後）、UA/client hints/version/build/launch signature/XSP `os`/IP 単独の不一致では失効しませんでした。`discord_identity/checker.py`、CLI `check`、`tests/test_checker.py`、ドキュメントを追加。Python tests 68、Worker tests 89。
- 2026-12-23/24: 失効条件・回避策の網羅調査（セクション12）を追加。XSP `browser` の完全一致ルールを Chrome/Firefox/Safari/Desktop/Phoenix/Edge/Brave/Opera/Samsung Internet/Android/iOS handoff token で確認（大文字小文字/空白/非文字列/null/空文字は失効、欠落/壊れた XSP は無視、重複 key は最後が有効）。最小 header は20以上の UA で生存。Gateway IDENTIFY は `properties.browser` のみをチェック。REST endpoint/header/auth variant は生存。Handoff target の Chrome 131 Windows、Firefox macOS、Safari macOS、Desktop Windows、Android、Phoenix stable/development Windows、Desktop macOS、Edge Windows、Chrome Android、Discord iOS、Brave Windows、Opera Windows、Samsung Internet Android、Firefox Android、Safari iOS を REST + Gateway READY + session `client_info` で検証。Firefox UA + XSP `browser="Chrome"` のハイブリッドは生存し `platform=Chrome` と記録され、バインドが UA ではなく XSP `browser` であることを確認。Handoff token は single-use、IP bound、短命（15秒/33秒で `TOKEN_EXPIRED` を観測）、exchange は shared resource rate limit（`40062`）。Remote auth finish は Android handoff token でもアカウントのパスワード（`60003`）が必要。パスワードを使うと `/mfa/finish` と `remote-auth/finish` は成功（204）するが、最後の `remote-auth/login` は hCaptcha（`400 captcha-required`）でブロックされる。NoneCap で challenge は解けたが Discord は token を拒否（solver UA 不一致 → `400` 新しい captcha、solver UA 一致 → `404` `20042` invalid ticket）。One-time login は email ticket が必要（`20049`）。`POST /auth/logout` はそのトークンのみを失効。`POST /auth/sessions/logout` はパスワードが必要で、実 handoff session hash では `204` を返し source は `200` のまま。Handoff create に `minimal_headers` option、CLI に `--minimal-headers` flag を追加。README/AGENTS/REPORT を更新。Python tests 70、Worker tests 89。
