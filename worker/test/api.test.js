import assert from "node:assert/strict";
import test from "node:test";

import worker from "../src/index.js";

async function call(pathname, init = {}) {
  const response = await worker.fetch(
    new Request(`https://example.test${pathname}`, init),
  );
  const text = await response.text();
  let body = null;
  try {
    body = JSON.parse(text);
  } catch {
    // non-JSON response
  }
  return { response, body, text };
}

test("landing page, API document, health, and legacy redirects", async () => {
  const root = await call("/");
  assert.equal(root.response.status, 200);
  assert.match(root.response.headers.get("content-type"), /^text\/html/);
  assert.match(root.text, /discord-identity/);
  assert.match(root.text, /https:\/\/mee\.bar\/api/);
  assert.match(root.text, /\/api\/v1\/identity/);
  assert.equal(root.body, null);

  const api = await call("/api");
  assert.equal(api.response.status, 200);
  assert.equal(api.body.name, "discord-identity-api");
  assert.equal(api.body.token_required, false);
  assert.equal(api.body.accepts_tokens_or_cookies, false);
  assert.equal(api.body.base_url, "https://example.test/api");
  assert.equal(api.body.endpoints.health, "GET /api/v1/health");
  assert.equal(
    api.body.examples.identity,
    "https://example.test/api/v1/identity/chrome-windows",
  );
  assert.equal(api.response.headers.get("access-control-allow-origin"), "*");

  const health = await call("/api/v1/health");
  assert.equal(health.response.status, 200);
  assert.deepEqual(health.body, {
    ok: true,
    service: "discord-identity-api",
    version: "1",
  });

  const legacy = await call("/v1/health?x=1");
  assert.equal(legacy.response.status, 308);
  assert.equal(
    legacy.response.headers.get("location"),
    "https://example.test/api/v1/health?x=1",
  );

  const docs = await call("/docs");
  assert.equal(docs.response.status, 302);
  assert.equal(docs.response.headers.get("location"), "/");
});

test("TLS impersonation metadata", async () => {
  const tls = await call("/api/v1/tls/chrome-windows");
  assert.equal(tls.response.status, 200);
  assert.equal(tls.body.profile.id, "chrome-windows");
  assert.equal(tls.body.tls.profile_target, "chrome154");
  assert.equal(tls.body.tls.recommended_backend, "impit");
  assert.equal(tls.body.tls.recommended_target, "chrome155");
  assert.equal(tls.body.tls.backends.impit.target, "chrome155");
  assert.equal(tls.body.tls.backends.curl_cffi.target, "chrome154");
  assert.equal(tls.body.tls.backends.primp.target, "chrome_154");
  assert.equal(tls.body.tls.backends.primp.options.impersonate_os, "windows");
  assert.equal(tls.body.tls.backends.rnet.target, "Chrome137");
  assert.equal(tls.body.tls.backends.wreq.target, "Chrome154");
  assert.equal(tls.body.tls.backends.tls_client.target, "chrome_152");
  assert.match(tls.body.tls.note, /Cloudflare Workers cannot change/);

  const safari = await call("/api/v1/tls/safari-macos");
  assert.equal(safari.body.tls.recommended_backend, "curl_cffi");
  assert.equal(safari.body.tls.backends.impit, null);
  assert.equal(safari.body.tls.backends.primp.target, "safari_26.4");
  assert.equal(safari.body.tls.backends.primp.options.impersonate_os, "macos");

  const android = await call("/api/v1/tls/discord-android");
  assert.equal(android.body.tls.recommended_backend, "curl_cffi");
  assert.equal(android.body.tls.backends.impit.target, "chrome131");
  assert.equal(android.body.tls.backends.wreq.target, "OkHttp5");
  assert.equal(android.body.tls.backends.tls_client.target, "okhttp4_android_13");

  const byQuery = await call("/api/v1/tls?profile=iphone");
  assert.equal(byQuery.response.status, 200);
  assert.equal(byQuery.body.profile.id, "discord-ios");

  const missing = await call("/api/v1/tls");
  assert.equal(missing.response.status, 400);
  assert.equal(missing.body.error, "profile_required");

  const identity = await call("/api/v1/identity/chrome-windows");
  assert.equal(identity.body.tls.recommended_backend, "impit");
  assert.equal(identity.body.tls.backends.curl_cffi.target, "chrome154");
  const properties = await call("/api/v1/properties/chrome-windows");
  assert.equal(properties.body.tls.recommended_backend, "impit");
  const detail = await call("/api/v1/profiles/chrome-windows");
  assert.equal(detail.body.tls.recommended_backend, "impit");
});

test("profile list and filters", async () => {
  const all = await call("/api/v1/profiles");
  assert.equal(all.response.status, 200);
  assert.equal(all.body.count, 60);
  assert.ok(all.body.profiles.some((profile) => profile.id === "chrome-windows"));
  assert.equal(all.body.aliases.iphone, "discord-ios");

  const desktop = await call("/api/v1/profiles?kind=desktop&platform=windows");
  assert.equal(desktop.response.status, 200);
  assert.ok(desktop.body.count > 0);
  assert.ok(desktop.body.profiles.every((profile) => profile.kind === "desktop"));
  assert.ok(desktop.body.profiles.every((profile) => profile.platform === "windows"));

  const invalid = await call("/api/v1/profiles?kind=nope");
  assert.equal(invalid.response.status, 400);
  assert.equal(invalid.body.error, "invalid_filter");
});

test("profile detail and aliases", async () => {
  const detail = await call("/api/v1/profiles/iphone");
  assert.equal(detail.response.status, 200);
  assert.equal(detail.body.profile.id, "discord-ios");
  assert.ok(detail.body.aliases.includes("iphone"));
  assert.equal(detail.body.profile.kind, "mobile_app");
});

test("GET identity returns coherent identity without credentials", async () => {
  const query = new URLSearchParams({
    locale: "ja",
    timezone: "Asia/Tokyo",
    app_state: "focused",
    launch_id: "00000000-0000-4000-8000-000000000001",
    launch_signature: "00000000-0000-4000-8000-000000000002",
    heartbeat_session_id: "00000000-0000-4000-8000-000000000003",
    fingerprint: "fp-test",
    installation_id: "inst-test",
  });
  const { response, body } = await call(`/api/v1/identity/chrome-windows?${query}`);
  assert.equal(response.status, 200);
  assert.equal(body.profile.id, "chrome-windows");
  assert.equal(body.identity.locale, "ja");
  assert.equal(body.identity.timezone, "Asia/Tokyo");
  assert.equal(body.identity.app_state, "focused");
  assert.equal(body.identity.client_launch_id, "00000000-0000-4000-8000-000000000001");
  assert.equal(body.identity.launch_signature, "00000000-0000-4000-8000-000000000002");
  assert.equal(
    body.identity.client_heartbeat_session_id,
    "00000000-0000-4000-8000-000000000003",
  );
  assert.equal(body.headers.Authorization, undefined);
  assert.equal(body.headers.Cookie, undefined);
  assert.equal(body.headers["X-Fingerprint"], "fp-test");
  assert.equal(body.headers["X-Installation-ID"], "inst-test");
  assert.equal(body.headers["Content-Type"], "application/json");
  assert.equal(body.gateway.identify.op, 2);
  assert.equal(body.gateway.identify.d.token, undefined);
  assert.equal(body.gateway.identify.d.properties.installation_id, "inst-test");
  assert.equal(body.gateway.url, "wss://gateway.discord.gg/?v=9&encoding=json&compress=zstd-stream");
  assert.equal(body.metadata.token_required, false);
  assert.equal(body.metadata.authorization_included, false);
  assert.equal(body.metadata.cookie_included, false);
  assert.equal(response.headers.get("cache-control"), "no-store");
});

test("POST identity supports aliases and mobile profile", async () => {
  const { response, body } = await call("/api/v1/identity", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ profile: "iphone", locale: "ja", app_state: "active" }),
  });
  assert.equal(response.status, 200);
  assert.equal(body.profile.id, "discord-ios");
  assert.equal(body.profile.kind, "mobile_app");
  assert.equal(body.identity.app_state, "active");
  assert.equal(body.identity.locale, "ja");
  assert.match(body.headers["User-Agent"], /^Discord\/\d+ CFNetwork\//);
  assert.equal(body.headers.Origin, undefined);
  assert.equal(body.headers.Cookie, undefined);
  assert.equal(body.headers.Authorization, undefined);
  assert.equal(body.gateway.identify.d.compress, true);
  assert.equal(body.gateway.url, "wss://gateway.discord.gg/?v=9&encoding=json");
});

test("properties endpoint and cordapi-style alias", async () => {
  const properties = await call("/api/v1/properties/discord-desktop-stable-windows");
  assert.equal(properties.response.status, 200);
  assert.equal(properties.body.profile.id, "discord-desktop-stable-windows");
  assert.equal(properties.body.properties.browser, "Discord Client");
  assert.ok(properties.body.encoded.length > 20);
  assert.equal(properties.body.extra_gateway_properties.is_fast_connect, false);
  assert.equal(properties.body.headers.Authorization, undefined);
  assert.equal(properties.body.gateway_headers.Authorization, undefined);

  const alias = await call("/api/v2/properties/chrome-windows");
  assert.equal(alias.response.status, 200);
  assert.equal(alias.body.profile.id, "chrome-windows");
  assert.equal(alias.body.properties.browser, "Chrome");
});

test("tokens and cookies are rejected without echoing values", async () => {
  for (const pathname of [
    "/api/v1/identity/chrome-windows?token=SUPER_SECRET",
    "/api/v1/identity/chrome-windows?authorization=SUPER_SECRET",
    "/api/v1/identity/chrome-windows?cookies=SUPER_SECRET",
    "/api/v2/properties/chrome-windows?access_token=SUPER_SECRET",
  ]) {
    const result = await call(pathname);
    assert.equal(result.response.status, 400);
    assert.equal(result.body.error, "tokens_not_accepted");
    assert.equal(result.text.includes("SUPER_SECRET"), false);
  }

  const bodyResult = await call("/api/v1/identity", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ profile: "chrome-windows", handoff_token: "SUPER_SECRET" }),
  });
  assert.equal(bodyResult.response.status, 400);
  assert.equal(bodyResult.body.error, "tokens_not_accepted");
  assert.equal(bodyResult.text.includes("SUPER_SECRET"), false);
});

test("validation errors", async () => {
  const missingProfile = await call("/api/v1/identity");
  assert.equal(missingProfile.response.status, 400);
  assert.equal(missingProfile.body.error, "profile_required");

  const unknown = await call("/api/v1/identity/does-not-exist");
  assert.equal(unknown.response.status, 404);
  assert.equal(unknown.body.error, "PROFILE_NOT_FOUND");

  const badState = await call("/api/v1/identity/chrome-windows?app_state=nope");
  assert.equal(badState.response.status, 400);
  assert.equal(badState.body.error, "invalid_option");

  const unsupported = await call("/api/v1/identity/chrome-windows?foo=bar");
  assert.equal(unsupported.response.status, 400);
  assert.equal(unsupported.body.error, "unsupported_option");

  const invalidJson = await call("/api/v1/identity", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: "{not json",
  });
  assert.equal(invalidJson.response.status, 400);
  assert.equal(invalidJson.body.error, "invalid_json");

  const badTimestamp = await call(
    "/api/v1/identity/chrome-windows?initialization_timestamp=nope",
  );
  assert.equal(badTimestamp.response.status, 400);
  assert.equal(badTimestamp.body.error, "invalid_option");
});

test("method and CORS handling", async () => {
  const options = await call("/api/v1/identity/chrome-windows", { method: "OPTIONS" });
  assert.equal(options.response.status, 204);
  assert.equal(options.response.headers.get("access-control-allow-origin"), "*");
  assert.equal(options.response.headers.get("access-control-allow-methods"), "GET, POST, OPTIONS");

  const notAllowed = await call("/api/v1/identity/chrome-windows", { method: "DELETE" });
  assert.equal(notAllowed.response.status, 405);
  assert.equal(notAllowed.body.error, "method_not_allowed");
  assert.equal(notAllowed.body.details.allow, "GET, POST, OPTIONS");
});

test("identity response ignores incoming Authorization header", async () => {
  const result = await call("/api/v1/identity/chrome-windows", {
    headers: { authorization: "Bearer SHOULD_NOT_BE_FORWARDED" },
  });
  assert.equal(result.response.status, 200);
  assert.equal(result.text.includes("SHOULD_NOT_BE_FORWARDED"), false);
  assert.equal(result.body.headers.Authorization, undefined);
});

test("custom user_agent derives a matching profile", async () => {
  const ua =
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 " +
    "(KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36";
  const query = new URLSearchParams({ user_agent: ua });
  const { response, body } = await call(`/api/v1/identity?${query}`);
  assert.equal(response.status, 200);
  assert.equal(body.profile.id, "chrome-windows");
  assert.equal(body.profile.browser_version, "142.0.0.0");
  assert.equal(body.headers["User-Agent"], ua);
  assert.equal(body.headers["Sec-CH-UA"], '"Chromium";v="142", "Google Chrome";v="142", "Not_A Brand";v="99"');
  assert.equal(body.properties.browser_version, "142.0.0.0");
  assert.equal(body.properties.browser_user_agent, ua);
  assert.equal(body.tls_impersonate, "chrome142");
  assert.equal(body.tls.recommended_backend, "impit");
  assert.equal(body.tls.recommended_target, "chrome142");
  assert.equal(body.tls.backends.curl_cffi.target, "chrome142");
  assert.equal(body.tls.backends.impit.target, "chrome142");
  assert.equal(body.metadata.profile_source, "user_agent");
  assert.equal(body.metadata.user_agent_overridden, true);
  assert.equal(body.metadata.xsp_overridden, false);
  assert.equal(body.headers.Authorization, undefined);
  assert.equal(body.gateway.identify.d.token, undefined);
});

test("custom user_agent works with explicit profile and rejects mismatch", async () => {
  const chrome142 =
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 " +
    "(KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36";
  const explicit = await call("/api/v1/identity", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ profile: "brave-windows", user_agent: chrome142 }),
  });
  assert.equal(explicit.response.status, 200);
  assert.equal(explicit.body.profile.id, "brave-windows");
  assert.match(explicit.body.headers["Sec-CH-UA"], /"Brave";v="142"/);
  assert.equal(explicit.body.metadata.profile_source, "requested");

  const firefox =
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:162.0) Gecko/20100101 Firefox/162.0";
  const mismatch = await call("/api/v1/identity/chrome-windows", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ user_agent: firefox }),
  });
  assert.equal(mismatch.response.status, 400);
  assert.equal(mismatch.body.error, "USER_AGENT_MISMATCH");

  const unsupported = await call("/api/v1/identity", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ user_agent: "MyCustomClient/1.0" }),
  });
  assert.equal(unsupported.response.status, 400);
  assert.equal(unsupported.body.error, "UNSUPPORTED_USER_AGENT");
});

test("xsp override merges into properties, headers and IDENTIFY", async () => {
  const override = {
    browser: "CustomBrowser",
    browser_version: "999.0.0.0",
    custom_field: "custom-value",
  };
  const { response, body } = await call("/api/v1/identity/chrome-windows", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ xsp: override }),
  });
  assert.equal(response.status, 200);
  assert.equal(body.properties.browser, "CustomBrowser");
  assert.equal(body.properties.browser_version, "999.0.0.0");
  assert.equal(body.properties.custom_field, "custom-value");
  assert.equal(body.gateway.identify.d.properties.custom_field, "custom-value");
  const decoded = JSON.parse(Buffer.from(body.encoded, "base64").toString("utf8"));
  assert.equal(decoded.browser, "CustomBrowser");
  assert.equal(decoded.custom_field, "custom-value");
  assert.equal(body.metadata.xsp_overridden, true);

  const base64 = Buffer.from(JSON.stringify({ custom_field: "b64-value" })).toString(
    "base64",
  );
  const viaB64 = await call(
    `/api/v1/identity/chrome-windows?xsp_b64=${encodeURIComponent(base64)}`,
  );
  assert.equal(viaB64.response.status, 200);
  assert.equal(viaB64.body.properties.custom_field, "b64-value");

  const viaJsonString = await call(
    `/api/v1/identity/chrome-windows?xsp=${encodeURIComponent(
      JSON.stringify({ custom_field: "json-string-value" }),
    )}`,
  );
  assert.equal(viaJsonString.response.status, 200);
  assert.equal(viaJsonString.body.properties.custom_field, "json-string-value");
});

test("xsp validation rejects invalid and dangerous payloads", async () => {
  const arrayBody = await call("/api/v1/identity/chrome-windows", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ xsp: ["not", "object"] }),
  });
  assert.equal(arrayBody.response.status, 400);
  assert.equal(arrayBody.body.error, "invalid_option");

  const badB64 = await call(
    "/api/v1/identity/chrome-windows?xsp_b64=not-base64-json",
  );
  assert.equal(badB64.response.status, 400);
  assert.equal(badB64.body.error, "invalid_option");

  const protoBody = await call("/api/v1/identity/chrome-windows", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: '{"xsp":{"__proto__":{"polluted":true}}}',
  });
  assert.equal(protoBody.response.status, 400);
  assert.equal(protoBody.body.error, "invalid_option");

  const badUa = await call("/api/v1/identity/chrome-windows", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ xsp: { browser_user_agent: 123 } }),
  });
  assert.equal(badUa.response.status, 400);
  assert.equal(badUa.body.error, "invalid_option");
});

test("xsp session fields stay consistent with identity, headers and OP41", async () => {
  const launchId = "11111111-1111-4111-8111-111111111111";
  const signature = "22222222-2222-4222-8222-222222222222";
  const heartbeat = "33333333-3333-4333-8333-333333333333";
  const { response, body } = await call("/api/v1/identity/chrome-windows", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({
      xsp: {
        client_launch_id: launchId,
        launch_signature: signature,
        client_heartbeat_session_id: heartbeat,
        client_app_state: "focused",
        system_locale: "ja",
        device_vendor_id: "dev-override",
      },
    }),
  });
  assert.equal(response.status, 200);
  assert.equal(body.identity.client_launch_id, launchId);
  assert.equal(body.identity.launch_signature, signature);
  assert.equal(body.identity.client_heartbeat_session_id, heartbeat);
  assert.equal(body.identity.app_state, "focused");
  assert.equal(body.identity.locale, "ja");
  assert.equal(body.identity.device_vendor_id, "dev-override");
  assert.match(body.headers["Accept-Language"], /^ja/);
  assert.equal(body.headers["X-Discord-Locale"], "ja");
  assert.equal(body.properties.client_launch_id, launchId);
  assert.equal(body.properties.system_locale, "ja");
  assert.equal(body.properties.device_vendor_id, "dev-override");
  assert.equal(body.gateway.time_spent.d.client_launch_id, launchId);
  assert.equal(body.gateway.time_spent.d.session_id, heartbeat);
  assert.equal(body.gateway.identify.d.properties.client_launch_id, launchId);
});

test("custom user_agent can come from xsp.browser_user_agent", async () => {
  const ua =
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 " +
    "(KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36";
  const { response, body } = await call("/api/v1/identity", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ xsp: { browser_user_agent: ua, custom: "1" } }),
  });
  assert.equal(response.status, 200);
  assert.equal(body.profile.id, "chrome-windows");
  assert.equal(body.headers["User-Agent"], ua);
  assert.equal(body.properties.browser_version, "142.0.0.0");
  assert.equal(body.properties.custom, "1");
});
