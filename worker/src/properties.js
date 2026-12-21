/**
 * Discord client properties, client hints, launch signatures and locale helpers.
 * Mirrors discord_identity/properties.py and models.py.
 */

export const CLIENT_MOD_BITS = 0x801010081008002081004001000800n;

const CHROMIUM_GREASE_CHARS = [" ", "(", ":", "-", ".", "/", ")", ";", "=", "?", "_"];
const CHROMIUM_GREASE_VERSIONS = ["8", "99", "24"];
const CHROMIUM_ORDERS = {
  2: [
    [0, 1],
    [1, 0],
  ],
  3: [
    [0, 1, 2],
    [0, 2, 1],
    [1, 0, 2],
    [1, 2, 0],
    [2, 0, 1],
    [2, 1, 0],
  ],
};

function uuidToBigInt(uuid) {
  return BigInt("0x" + uuid.replaceAll("-", ""));
}

function bigIntToUuid(value) {
  const hex = value.toString(16).padStart(32, "0");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

export function generateLaunchSignature() {
  const raw = uuidToBigInt(crypto.randomUUID());
  const masked = raw & ~CLIENT_MOD_BITS & ((1n << 128n) - 1n);
  return bigIntToUuid(masked);
}

export function generateMobileLaunchSignature() {
  const ms = BigInt(Date.now());
  const nanos = ms * 1000000n + BigInt(Math.floor(Math.random() * 1000000));
  return nanos.toString();
}

export function generateDeviceVendorId(profile) {
  const value = crypto.randomUUID();
  return profile.platform === "ios" ? value.toUpperCase() : value;
}

export function normalizeLocale(locale) {
  const value = String(locale || "en-US").trim().replaceAll("_", "-");
  return value || "en-US";
}

export function acceptLanguageFor(locale) {
  const loc = normalizeLocale(locale);
  const base = loc.split("-")[0].toLowerCase();
  if (base === "ja") return "ja,en-US;q=0.9,en;q=0.8";
  if (base === "en") return "en-US,en;q=0.9";
  return `${loc},en-US;q=0.9,en;q=0.8`;
}

export function discordLocaleFor(locale) {
  const loc = normalizeLocale(locale);
  const parts = loc.split("-");
  const language = parts[0].toLowerCase();
  const region = parts.length > 1 ? parts[1].toUpperCase() : "";
  if (language === "en") return region === "GB" ? "en-GB" : "en-US";
  if (language === "ja") return "ja";
  if (language === "es") return region && region !== "ES" ? "es-419" : "es-ES";
  if (language === "pt") return "pt-BR";
  if (language === "zh") {
    return ["TW", "HK", "MO", "HANT"].includes(region) ? "zh-TW" : "zh-CN";
  }
  if (language === "nb" || language === "nn") return "no";
  return loc || "en-US";
}

export function chromiumBrandVersions(major, brand, brandVersion) {
  const seed = Number(major);
  const grease = `Not${CHROMIUM_GREASE_CHARS[seed % CHROMIUM_GREASE_CHARS.length]}A${
    CHROMIUM_GREASE_CHARS[(seed + 1) % CHROMIUM_GREASE_CHARS.length]
  }Brand`;
  const greaseVersion = CHROMIUM_GREASE_VERSIONS[seed % CHROMIUM_GREASE_VERSIONS.length];
  const brands = [
    [grease, greaseVersion],
    ["Chromium", String(major)],
  ];
  if (brand) brands.push([brand, String(brandVersion || major)]);
  const orders = CHROMIUM_ORDERS[brands.length];
  const order = orders[seed % orders.length];
  const shuffled = new Array(brands.length).fill(["", ""]);
  order.forEach((pos, index) => {
    shuffled[pos] = brands[index];
  });
  return shuffled;
}

export function secChUa(major, brand, brandVersion) {
  return chromiumBrandVersions(major, brand, brandVersion)
    .map(([name, version]) => `"${name}";v="${version}"`)
    .join(", ");
}

export function chromiumClientHints({ browserType, platform, major, brandVersion }) {
  const brandMap = {
    chrome: "Google Chrome",
    brave: "Brave",
    edge: "Microsoft Edge",
    opera: "Opera",
    samsung_internet: "Samsung Internet",
    vivaldi: "Google Chrome",
    chromium: null,
    electron: null,
    phoenix: null,
  };
  const brand = Object.prototype.hasOwnProperty.call(brandMap, browserType)
    ? brandMap[browserType]
    : "Google Chrome";
  const platformLabel = {
    windows: "Windows",
    macos: "macOS",
    linux: "Linux",
    android: "Android",
    ios: "iOS",
  }[platform] ?? platform;
  return {
    Priority: "u=0, i",
    "Sec-CH-UA": secChUa(major, brand, brandVersion),
    "Sec-CH-UA-Mobile": ["android", "ios"].includes(platform) ? "?1" : "?0",
    "Sec-CH-UA-Platform": `"${platformLabel}"`,
  };
}

export function firefoxClientHints() {
  return { "Alt-Used": "discord.com", TE: "trailers" };
}

export function safariClientHints() {
  return { Priority: "u=3, i" };
}

export function buildSuperProperties(
  profile,
  {
    launch_id: launchId,
    launch_signature: launchSignature,
    heartbeat_session_id: heartbeatSessionId,
    app_state: appState,
    device_vendor_id: deviceVendorId = "",
    locale,
  },
) {
  const loc = normalizeLocale(locale || profile.locale);
  const extra = profile.extra_properties || {};
  let props;

  if (profile.kind === "web") {
    props = {
      os: profile.os_name,
      browser: profile.browser,
      device: profile.device || "",
      system_locale: loc,
      has_client_mods: false,
      browser_user_agent: profile.user_agent,
      browser_version: profile.browser_version,
      os_version: profile.os_version,
      referrer: "",
      referring_domain: "",
      referrer_current: "",
      referring_domain_current: "",
      release_channel: profile.release_channel,
      client_build_number: profile.client_build_number,
      client_event_source: null,
      client_launch_id: launchId,
      launch_signature: launchSignature,
      client_heartbeat_session_id: heartbeatSessionId,
      client_app_state: appState,
    };
  } else if (profile.kind === "desktop") {
    if (profile.family === "discord_phoenix") {
      props = {
        os: profile.os_name,
        browser: profile.browser || "Discord Client",
        device: profile.device,
        device_model_name: profile.device_model_name,
        system_locale: loc,
        has_client_mods: false,
        client_version: profile.client_version,
        release_channel: profile.release_channel,
        device_vendor_id: profile.device_vendor_id,
        design_id: profile.design_id ?? 0,
        browser_user_agent: profile.user_agent,
        browser_version: profile.browser_version,
        os_version: profile.os_version,
        os_version_is_release: profile.os_version_is_release ?? true,
        os_sdk_version:
          profile.os_sdk_version !== null && profile.os_sdk_version !== undefined
            ? String(profile.os_sdk_version)
            : "",
        client_build_number: profile.client_build_number,
        client_event_source: null,
        client_launch_id: launchId,
        install_source: profile.install_source || "standalone",
        launch_signature: launchSignature,
        client_heartbeat_session_id: heartbeatSessionId,
        client_app_state: appState,
        os_arch: profile.os_arch,
        app_arch: profile.app_arch,
        window_manager: extra.window_manager || "",
        distro: extra.distro || "",
        runtime_environment: extra.runtime_environment || "native",
        display_server: extra.display_server || "",
        os_build_revision: profile.os_build_revision,
        native_build_number: profile.native_build_number ?? profile.client_build_number,
      };
    } else {
      props = {
        os: profile.os_name,
        browser: profile.browser || "Discord Client",
        release_channel: profile.release_channel,
        client_version: profile.client_version,
        os_version: profile.os_version,
        os_arch: profile.os_arch,
        app_arch: profile.app_arch,
        system_locale: loc,
        has_client_mods: false,
        client_launch_id: launchId,
        browser_user_agent: profile.user_agent,
        browser_version: profile.browser_version,
      };
      if (profile.os_version_is_release !== null && profile.os_version_is_release !== undefined) {
        props.os_version_is_release = profile.os_version_is_release;
      }
      if (profile.os_sdk_version !== null && profile.os_sdk_version !== undefined) {
        props.os_sdk_version = String(profile.os_sdk_version);
      }
      if (profile.os_build_revision) {
        props.os_build_revision = profile.os_build_revision;
      }
      props.client_build_number = profile.client_build_number;
      if (profile.native_build_number !== null && profile.native_build_number !== undefined) {
        props.native_build_number = profile.native_build_number;
      }
      props.client_event_source = null;
      props.launch_signature = launchSignature;
      props.client_heartbeat_session_id = heartbeatSessionId;
      props.client_app_state = appState;
    }
  } else if (profile.kind === "mobile_app") {
    props = {
      os: profile.os_name,
      browser: profile.browser,
      device: profile.device,
      system_locale: loc,
      has_client_mods: false,
      client_version: profile.client_version,
      release_channel: profile.release_channel,
      device_vendor_id: deviceVendorId,
      design_id: profile.design_id ?? 2,
      browser_user_agent: "",
      browser_version: "",
      os_version: profile.os_version,
    };
    if (profile.os_sdk_version !== null && profile.os_sdk_version !== undefined) {
      props.os_sdk_version = String(profile.os_sdk_version);
    }
    Object.assign(props, {
      client_build_number: profile.client_build_number,
      client_event_source: null,
      client_launch_id: launchId,
      launch_signature: launchSignature,
      client_heartbeat_session_id: heartbeatSessionId,
      client_app_state: appState,
    });
  } else {
    throw new Error(`Unknown profile kind: ${profile.kind}`);
  }

  for (const [key, value] of Object.entries(extra)) {
    props[key] = value;
  }
  return props;
}

export function compactJson(data) {
  return JSON.stringify(data);
}

export function encodeSuperProperties(props) {
  const bytes = new TextEncoder().encode(compactJson(props));
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary);
}
