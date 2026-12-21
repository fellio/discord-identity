import assert from "node:assert/strict";
import test from "node:test";

import { PROFILES } from "../src/profiles.js";
import { getProfile } from "../src/identity.js";
import {
  UserAgentError,
  applyUserAgentToProfile,
  parseUserAgent,
  profileFromUserAgent,
} from "../src/useragent.js";

const ROUNDTRIP_FIELDS = [
  "kind",
  "family",
  "platform",
  "browser",
  "browser_type",
  "browser_major",
  "browser_version",
  "client_version",
  "client_build_number",
  "native_build_number",
  "os_name",
  "os_version",
  "client_hints",
  "uses_client_hints",
  "tls_impersonate",
  "accept_encoding",
  "mobile",
  "browser_like",
  "user_agent",
];

test("all catalog user agents parse and round-trip through applyUserAgentToProfile", () => {
  for (const profile of Object.values(PROFILES)) {
    const parsed = parseUserAgent(profile.user_agent);
    assert.ok(parsed, `${profile.id}: parseUserAgent returned null`);
    const applied = applyUserAgentToProfile(profile, profile.user_agent);
    for (const field of ROUNDTRIP_FIELDS) {
      assert.deepStrictEqual(
        applied[field],
        profile[field],
        `${profile.id}: ${field}`,
      );
    }
  }
});

test("profileFromUserAgent derives stable profiles for unambiguous user agents", () => {
  for (const profile of Object.values(PROFILES)) {
    if (["brave", "vivaldi", "chromium"].includes(profile.family)) continue;
    if (profile.channel !== "stable") continue;
    if (profile.id === "discord-ipad") continue;
    const derived = profileFromUserAgent(profile.user_agent);
    for (const field of ROUNDTRIP_FIELDS) {
      assert.deepStrictEqual(
        derived[field],
        profile[field],
        `${profile.id}: ${field}`,
      );
    }
  }
});

test("Chrome 142 Windows derives exact version, hints and TLS target", () => {
  const ua =
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 " +
    "(KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36";
  const profile = profileFromUserAgent(ua);
  assert.equal(profile.id, "chrome-windows");
  assert.equal(profile.browser_version, "142.0.0.0");
  assert.equal(profile.browser_major, 142);
  assert.equal(profile.tls_impersonate, "chrome142");
  assert.deepStrictEqual(profile.client_hints, {
    Priority: "u=0, i",
    "Sec-CH-UA": '"Chromium";v="142", "Google Chrome";v="142", "Not_A Brand";v="99"',
    "Sec-CH-UA-Mobile": "?0",
    "Sec-CH-UA-Platform": '"Windows"',
  });
});

test("Chrome-like profiles keep their brand hints when given a custom version", () => {
  const ua =
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 " +
    "(KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36";
  const brave = applyUserAgentToProfile(getProfile("brave-windows"), ua);
  assert.equal(brave.family, "brave");
  assert.equal(brave.browser_type, "brave");
  assert.match(brave.client_hints["Sec-CH-UA"], /"Brave";v="142"/);
  assert.equal(brave.tls_impersonate, "chrome142");

  const chromium = applyUserAgentToProfile(getProfile("chromium-windows"), ua);
  assert.equal(chromium.family, "chromium");
  assert.equal(chromium.client_hints["Sec-CH-UA"].includes("Google Chrome"), false);
});

test("mobile and desktop user agents derive their client families", () => {
  const edge = profileFromUserAgent(
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 " +
      "(KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36 Edg/159.0.0.0",
  );
  assert.equal(edge.id, "edge-windows");
  assert.equal(edge.browser, "Edge");

  const firefox = profileFromUserAgent(
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:162.0) Gecko/20100101 Firefox/162.0",
  );
  assert.equal(firefox.id, "firefox-windows");
  assert.equal(firefox.browser, "Firefox");

  const safari = profileFromUserAgent(
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 " +
      "(KHTML, like Gecko) Version/26.0 Safari/605.1.15",
  );
  assert.equal(safari.id, "safari-macos");
  assert.equal(safari.browser, "Safari");

  const android = profileFromUserAgent(
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 " +
      "(KHTML, like Gecko) Chrome/160.0.0.0 Mobile Safari/537.36",
  );
  assert.equal(android.id, "chrome-android");
  assert.equal(android.browser, "Android Chrome");
  assert.equal(android.client_hints["Sec-CH-UA-Mobile"], "?1");

  const iphone = profileFromUserAgent(
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) AppleWebKit/605.1.15 " +
      "(KHTML, like Gecko) Version/18.6 Mobile/15E148 Safari/604.1",
  );
  assert.equal(iphone.id, "safari-ios");
  assert.equal(iphone.browser, "Mobile Safari");

  const discordAndroid = profileFromUserAgent("Discord-Android/316011;RNA");
  assert.equal(discordAndroid.id, "discord-android");
  assert.equal(discordAndroid.client_build_number, 316011);
  assert.equal(discordAndroid.client_version, "316.11 - rn");

  const discordIos = profileFromUserAgent(
    "Discord/58755 CFNetwork/1494.0.7 Darwin/23.4.0",
  );
  assert.equal(discordIos.id, "discord-ios");
  assert.equal(discordIos.client_build_number, 58755);

  const desktop = profileFromUserAgent(
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 " +
      "(KHTML, like Gecko) discord/1.0.9275 Chrome/152.0.7977.169 Electron/44.13.2 Safari/537.36",
  );
  assert.equal(desktop.id, "discord-desktop-stable-windows");
  assert.equal(desktop.browser_type, "electron");

  const phoenix = profileFromUserAgent(
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 " +
      "(KHTML, like Gecko) discord/2.0.101991 Chrome/152.0.7977.169 Electron/44.12.1 Safari/537.36",
  );
  assert.equal(phoenix.id, "discord-phoenix-stable-windows");
  assert.equal(phoenix.browser_type, "phoenix");
});

test("mismatched and unknown user agents are handled safely", () => {
  assert.throws(
    () =>
      applyUserAgentToProfile(
        getProfile("chrome-windows"),
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:162.0) Gecko/20100101 Firefox/162.0",
      ),
    (error) => error instanceof UserAgentError && error.code === "USER_AGENT_MISMATCH",
  );

  const custom = applyUserAgentToProfile(
    getProfile("chrome-windows"),
    "MyCustomClient/1.0",
  );
  assert.equal(custom.user_agent, "MyCustomClient/1.0");
  assert.equal(custom.browser_version, "160.0.0.0");

  assert.equal(parseUserAgent("MyCustomClient/1.0"), null);
  assert.throws(
    () => profileFromUserAgent("MyCustomClient/1.0"),
    (error) => error instanceof UserAgentError && error.code === "UNSUPPORTED_USER_AGENT",
  );
});
