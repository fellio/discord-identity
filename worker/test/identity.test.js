import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import {
  Identity,
  ProfileNotFoundError,
  getProfile,
  listProfiles,
} from "../src/identity.js";
import {
  CLIENT_MOD_BITS,
  chromiumClientHints,
  generateLaunchSignature,
  secChUa,
} from "../src/properties.js";
import { buildTlsInfo } from "../src/tls.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const fixtures = JSON.parse(
  fs.readFileSync(path.join(__dirname, "fixtures.json"), "utf8"),
);
const options = fixtures.identity_options;

for (const [profileId, expected] of Object.entries(fixtures.profiles)) {
  test(`python parity: ${profileId}`, () => {
    const identity = new Identity(getProfile(profileId), {
      locale: options.locale,
      timezone: options.timezone,
      app_state: options.app_state,
      launch_id: options.launch_id,
      launch_signature: expected.launch_signature,
      heartbeat_session_id: options.heartbeat_session_id,
      installation_id: options.installation_id,
      fingerprint: options.fingerprint,
      cookies: options.cookies,
      device_vendor_id: options.device_vendor_id,
      initialization_timestamp: options.initialization_timestamp_ms,
    });

    assert.deepStrictEqual(identity.describe(), expected.describe);
    assert.deepStrictEqual(identity.superProperties(), expected.super_properties);
    assert.equal(identity.encodedSuperProperties(), expected.encoded_super_properties);
    assert.deepStrictEqual(
      identity.restHeaders(null, {
        include_cookies: true,
        include_fingerprint: true,
        json_body: true,
      }),
      expected.headers,
    );
    assert.deepStrictEqual(
      identity.gatewayConnectHeaders(),
      expected.gateway_connect_headers,
    );
    assert.deepStrictEqual(
      identity.gatewayIdentify("TOKEN"),
      expected.gateway_identify,
    );
    assert.equal(identity.gatewayIdentifyJson("TOKEN"), expected.gateway_identify_json);
    assert.equal(identity.gatewayUrl(), expected.gateway_url);
    assert.deepStrictEqual(identity.qosHeartbeatPayload(), expected.qos_heartbeat);
    assert.deepStrictEqual(identity.timeSpentPayload(), expected.time_spent);
    assert.deepStrictEqual(buildTlsInfo(getProfile(profileId)), expected.tls);
  });
}

test("launch signature clears client mod bits", () => {
  const signature = generateLaunchSignature();
  const value = BigInt("0x" + signature.replaceAll("-", ""));
  assert.equal(value & CLIENT_MOD_BITS, 0n);
});

test("chrome 142 client hints match real Chrome 142", () => {
  assert.equal(
    secChUa(142, "Google Chrome"),
    '"Chromium";v="142", "Google Chrome";v="142", "Not_A Brand";v="99"',
  );
  assert.deepStrictEqual(
    chromiumClientHints({
      browserType: "chrome",
      platform: "windows",
      major: 142,
    }),
    {
      Priority: "u=0, i",
      "Sec-CH-UA": '"Chromium";v="142", "Google Chrome";v="142", "Not_A Brand";v="99"',
      "Sec-CH-UA-Mobile": "?0",
      "Sec-CH-UA-Platform": '"Windows"',
    },
  );
});

test("aliases and unknown profiles", () => {
  assert.equal(getProfile("iphone").id, "discord-ios");
  assert.equal(getProfile("desktop-stable").id, "discord-desktop-stable-windows");
  assert.throws(() => getProfile("nope"), ProfileNotFoundError);
});

test("catalog size", () => {
  assert.equal(listProfiles().length, 60);
});

test("qos heartbeat converts string versions and gatewayUrl handles null", () => {
  const identity = new Identity(getProfile("chrome-windows"));
  assert.equal(identity.qosHeartbeatPayload(0, { version: "32" }).d.qos.ver, 32);
  assert.equal(
    identity.gatewayUrl(null),
    "wss://gateway.discord.gg/?v=9&encoding=json&compress=zstd-stream",
  );
});
