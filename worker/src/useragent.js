/**
 * User-Agent parsing and profile derivation for custom UA support.
 */

import { PROFILES } from "./profiles.js";
import {
  chromiumClientHints,
  firefoxClientHints,
  safariClientHints,
} from "./properties.js";

const CHROME_TLS_TARGETS = [
  [154, "chrome154"],
  [152, "chrome152"],
  [151, "chrome151"],
  [150, "chrome150"],
  [146, "chrome146"],
  [145, "chrome145"],
  [142, "chrome142"],
  [136, "chrome136"],
  [133, "chrome133a"],
  [131, "chrome131"],
  [124, "chrome124"],
  [123, "chrome123"],
  [120, "chrome120"],
  [119, "chrome119"],
  [116, "chrome116"],
  [110, "chrome110"],
  [107, "chrome107"],
  [104, "chrome104"],
  [101, "chrome101"],
  [100, "chrome100"],
  [99, "chrome99"],
];

const FIREFOX_TLS_TARGETS = [
  [160, "firefox160"],
  [155, "firefox155"],
  [154, "firefox154"],
  [153, "firefox153"],
  [147, "firefox147"],
  [144, "firefox144"],
  [135, "firefox135"],
  [133, "firefox133"],
];

export class UserAgentError extends Error {
  constructor(code, message) {
    super(message);
    this.name = "UserAgentError";
    this.status = 400;
    this.code = code;
  }
}

function closestChromeTls(major) {
  for (const [minMajor, target] of CHROME_TLS_TARGETS) {
    if (major >= minMajor) return target;
  }
  return "chrome99";
}

function closestFirefoxTls(major) {
  for (const [minMajor, target] of FIREFOX_TLS_TARGETS) {
    if (major >= minMajor) return target;
  }
  return "firefox133";
}

function detectPlatform(ua) {
  if (/Windows NT/i.test(ua)) {
    return { platform: "windows", osName: "Windows", osVersion: "10" };
  }
  if (/Android/i.test(ua)) {
    const match = ua.match(/Android\s+([0-9.]+)/i);
    return {
      platform: "android",
      osName: "Android",
      osVersion: match ? match[1] : "10",
    };
  }
  if (/iPhone|iPad|iPod/i.test(ua)) {
    const match = ua.match(/OS\s+(\d+)[_.](\d+)(?:[_.](\d+))?/i);
    const osVersion = match
      ? `${match[1]}.${match[2]}${match[3] ? "." + match[3] : ""}`
      : "18.6";
    return { platform: "ios", osName: "iOS", osVersion };
  }
  if (/Macintosh|Mac OS X/i.test(ua)) {
    return { platform: "macos", osName: "Mac OS X", osVersion: "10.15.7" };
  }
  if (/Linux/i.test(ua)) {
    return { platform: "linux", osName: "Linux", osVersion: "" };
  }
  return null;
}

function majorOf(version) {
  const value = parseInt(String(version).split(".")[0], 10);
  return Number.isFinite(value) ? value : 0;
}

function decodeAndroidVersionCode(build) {
  if (!Number.isInteger(build) || build < 1000) return undefined;
  const major = Math.floor(build / 1000);
  const minor = build % 100;
  return `${major}.${minor} - rn`;
}

function webBase(ua, platform) {
  return {
    kind: "web",
    platform: platform.platform,
    os_name: platform.osName,
    os_version: platform.osVersion,
    user_agent: ua,
    browser_like: true,
    mobile: platform.platform === "android" || platform.platform === "ios",
    accept_encoding: "gzip, deflate, br, zstd",
    client_hints: {},
    uses_client_hints: false,
  };
}

export function parseUserAgent(userAgent) {
  if (typeof userAgent !== "string") return null;
  const ua = userAgent.trim();
  if (!ua || ua.length > 1024) return null;

  const androidApp = ua.match(/^Discord-Android\/(\d+);RNA$/);
  if (androidApp) {
    const build = Number(androidApp[1]);
    const clientVersion = decodeAndroidVersionCode(build);
    return {
      kind: "mobile_app",
      family: "discord_android",
      platform: "android",
      browser: "Discord Android",
      browser_type: "native_android",
      browser_major: 0,
      browser_version: "",
      client_version: clientVersion,
      client_build_number: build,
      os_name: "Android",
      client_hints: {},
      uses_client_hints: false,
      user_agent: ua,
      tls_impersonate: "chrome131_android",
      accept_encoding: "gzip, deflate",
      mobile: true,
      browser_like: false,
    };
  }

  const iosApp = ua.match(/^Discord\/(\d+) CFNetwork\/(\S+) Darwin\/(\S+)$/);
  if (iosApp) {
    return {
      kind: "mobile_app",
      family: "discord_ios",
      platform: "ios",
      browser: "Discord iOS",
      browser_type: "native_ios",
      browser_major: 0,
      browser_version: "",
      client_build_number: Number(iosApp[1]),
      os_name: "iOS",
      client_hints: {},
      uses_client_hints: false,
      user_agent: ua,
      tls_impersonate: "safari270_ios",
      accept_encoding: "gzip, deflate",
      mobile: true,
      browser_like: false,
    };
  }

  const desktop = ua.match(
    /discord\/([0-9][^\s]*) Chrome\/([0-9.]+) Electron\/([0-9.]+)/i,
  );
  if (desktop) {
    const platform = detectPlatform(ua);
    if (!platform) return null;
    const clientVersion = desktop[1];
    const chromiumMajor = majorOf(desktop[2]);
    const electronVersion = desktop[3];
    const isPhoenix = clientVersion.startsWith("2.");
    const hints = isPhoenix
      ? {}
      : chromiumClientHints({
          browserType: "electron",
          platform: platform.platform,
          major: chromiumMajor,
        });
    let nativeBuild;
    if (isPhoenix) {
      const parts = clientVersion.split(".");
      const parsed = parseInt(parts[parts.length - 1], 10);
      if (Number.isFinite(parsed)) nativeBuild = parsed;
    }
    return {
      kind: "desktop",
      family: isPhoenix ? "discord_phoenix" : "discord_desktop",
      platform: platform.platform,
      browser: "Discord Client",
      browser_type: isPhoenix ? "phoenix" : "electron",
      browser_major: chromiumMajor,
      browser_version: electronVersion,
      client_version: clientVersion,
      native_build_number: nativeBuild,
      os_name: platform.osName,
      client_hints: hints,
      uses_client_hints: !isPhoenix,
      user_agent: ua,
      tls_impersonate: "chrome152",
      accept_encoding: "gzip, deflate, br, zstd",
      mobile: false,
      browser_like: true,
    };
  }

  const platform = detectPlatform(ua);
  if (!platform) return null;
  const base = webBase(ua, platform);

  const edge = ua.match(/\bEdgA?\/(\d+(?:\.\d+)*)/);
  if (edge) {
    const chrome = ua.match(/\bChrome\/(\d+(?:\.\d+)*)/);
    const version = chrome ? chrome[1] : `${majorOf(edge[1])}.0.0.0`;
    const major = majorOf(version);
    return {
      ...base,
      family: "edge",
      browser: platform.platform === "android" ? "Android Edge" : "Edge",
      browser_type: "edge",
      browser_major: major,
      browser_version: version,
      client_hints: chromiumClientHints({
        browserType: "edge",
        platform: platform.platform,
        major,
      }),
      uses_client_hints: true,
      tls_impersonate:
        platform.platform === "android" ? "chrome131_android" : closestChromeTls(major),
    };
  }

  const opera = ua.match(/\bOPR\/(\d+(?:\.\d+)*)/);
  if (opera) {
    const chrome = ua.match(/\bChrome\/(\d+(?:\.\d+)*)/);
    const version = chrome ? chrome[1] : `${majorOf(opera[1])}.0.0.0`;
    const major = majorOf(version);
    return {
      ...base,
      family: "opera",
      browser: "Opera",
      browser_type: "opera",
      browser_major: major,
      browser_version: version,
      client_hints: chromiumClientHints({
        browserType: "opera",
        platform: platform.platform,
        major,
        brandVersion: String(majorOf(opera[1])),
      }),
      uses_client_hints: true,
      tls_impersonate:
        platform.platform === "android" ? "chrome131_android" : closestChromeTls(major),
    };
  }

  const samsung = ua.match(/\bSamsungBrowser\/(\d+(?:\.\d+)*)/);
  if (samsung) {
    const chrome = ua.match(/\bChrome\/(\d+(?:\.\d+)*)/);
    const version = chrome ? chrome[1] : "143.0.0.0";
    const major = majorOf(version);
    return {
      ...base,
      platform: "android",
      os_name: "Android",
      os_version: platform.platform === "android" ? platform.osVersion : "10",
      mobile: true,
      family: "samsung_internet",
      browser: "Android Chrome",
      browser_type: "samsung_internet",
      browser_major: major,
      browser_version: version,
      client_hints: chromiumClientHints({
        browserType: "samsung_internet",
        platform: "android",
        major,
        brandVersion: samsung[1],
      }),
      uses_client_hints: true,
      tls_impersonate: "chrome131_android",
    };
  }

  const chromeIos = ua.match(/\bCriOS\/(\d+(?:\.\d+)*)/);
  if (chromeIos) {
    const version = chromeIos[1];
    return {
      ...base,
      platform: "ios",
      os_name: "iOS",
      os_version: platform.platform === "ios" ? platform.osVersion : "18.6",
      mobile: true,
      family: "chrome",
      browser: "Chrome iOS",
      browser_type: "safari",
      browser_major: majorOf(version),
      browser_version: version,
      client_hints: {},
      uses_client_hints: false,
      tls_impersonate: "safari270_ios",
      accept_encoding: "gzip, deflate, br",
    };
  }

  const firefoxIos = ua.match(/\bFxiOS\/(\d+(?:\.\d+)*)/);
  if (firefoxIos) {
    const version = firefoxIos[1];
    return {
      ...base,
      platform: "ios",
      os_name: "iOS",
      os_version: platform.platform === "ios" ? platform.osVersion : "18.6",
      mobile: true,
      family: "firefox",
      browser: "Firefox iOS",
      browser_type: "safari",
      browser_major: majorOf(version),
      browser_version: version,
      client_hints: {},
      uses_client_hints: false,
      tls_impersonate: "safari270_ios",
      accept_encoding: "gzip, deflate, br",
    };
  }

  const firefox = ua.match(/\bFirefox\/(\d+(?:\.\d+)*)/);
  if (firefox) {
    const version = firefox[1];
    const major = majorOf(version);
    return {
      ...base,
      family: "firefox",
      browser: platform.platform === "android" ? "Android Firefox" : "Firefox",
      browser_type: "firefox",
      browser_major: major,
      browser_version: version,
      client_hints: firefoxClientHints(),
      uses_client_hints: true,
      tls_impersonate: closestFirefoxTls(major),
    };
  }

  const chrome = ua.match(/\bChrome\/(\d+(?:\.\d+)*)/);
  if (chrome) {
    const version = chrome[1];
    const major = majorOf(version);
    return {
      ...base,
      family: "chrome",
      browser: platform.platform === "android" ? "Android Chrome" : "Chrome",
      browser_type: "chrome",
      browser_major: major,
      browser_version: version,
      client_hints: chromiumClientHints({
        browserType: "chrome",
        platform: platform.platform,
        major,
      }),
      uses_client_hints: true,
      tls_impersonate:
        platform.platform === "android" ? "chrome131_android" : closestChromeTls(major),
    };
  }

  const safari = ua.match(/\bVersion\/(\d+(?:\.\d+)*)/);
  if (safari && /\bSafari\//.test(ua)) {
    const version = safari[1];
    const major = majorOf(version);
    return {
      ...base,
      family: "safari",
      browser: platform.platform === "ios" ? "Mobile Safari" : "Safari",
      browser_type: "safari",
      browser_major: major,
      browser_version: version,
      client_hints: safariClientHints(),
      uses_client_hints: true,
      tls_impersonate: platform.platform === "ios" ? "safari270_ios" : "safari270",
      accept_encoding: "gzip, deflate, br",
    };
  }

  return null;
}

const CHROME_LIKE_PROFILE_FAMILIES = new Set(["brave", "vivaldi", "chromium"]);

function isCompatible(profile, parsed) {
  if (profile.kind !== parsed.kind) return false;
  if (profile.platform !== parsed.platform) return false;
  if (profile.kind === "web") {
    if (profile.family === parsed.family) return true;
    return parsed.family === "chrome" && CHROME_LIKE_PROFILE_FAMILIES.has(profile.family);
  }
  return profile.family === parsed.family;
}

export function applyUserAgentToProfile(profile, userAgent) {
  const ua = String(userAgent || "").trim();
  if (!ua) return profile;
  const parsed = parseUserAgent(ua);
  if (!parsed) return { ...profile, user_agent: ua };
  if (!isCompatible(profile, parsed)) {
    throw new UserAgentError(
      "USER_AGENT_MISMATCH",
      "user_agent does not match the selected profile; omit profile to derive it from user_agent",
    );
  }

  const next = { ...profile, user_agent: ua };
  if (parsed.browser) {
    next.browser =
      profile.kind === "web" && CHROME_LIKE_PROFILE_FAMILIES.has(profile.family)
        ? profile.browser
        : parsed.browser;
  }
  if (parsed.browser_type) {
    next.browser_type =
      profile.kind === "web" && CHROME_LIKE_PROFILE_FAMILIES.has(profile.family)
        ? profile.browser_type
        : parsed.browser_type;
  }
  if (parsed.browser_major !== undefined) next.browser_major = parsed.browser_major;
  if (parsed.browser_version !== undefined) next.browser_version = parsed.browser_version;
  if (parsed.client_version !== undefined) next.client_version = parsed.client_version;
  if (parsed.client_build_number !== undefined) {
    next.client_build_number = parsed.client_build_number;
  }
  if (parsed.native_build_number !== undefined) {
    next.native_build_number = parsed.native_build_number;
  }
  if (parsed.os_name !== undefined) next.os_name = parsed.os_name;
  if (parsed.os_version !== undefined) next.os_version = parsed.os_version;
  if (parsed.client_hints !== undefined) {
    let hints = parsed.client_hints;
    if (
      profile.kind === "web" &&
      parsed.family === "chrome" &&
      CHROME_LIKE_PROFILE_FAMILIES.has(profile.family)
    ) {
      hints = chromiumClientHints({
        browserType: profile.family,
        platform: profile.platform,
        major: parsed.browser_major,
      });
    }
    next.client_hints = hints;
    next.uses_client_hints = Object.keys(hints).length > 0;
  }
  if (parsed.tls_impersonate) next.tls_impersonate = parsed.tls_impersonate;
  if (parsed.accept_encoding) next.accept_encoding = parsed.accept_encoding;
  if (parsed.mobile !== undefined) next.mobile = parsed.mobile;
  if (parsed.browser_like !== undefined) next.browser_like = parsed.browser_like;
  return next;
}

function baseProfileIdFor(parsed) {
  if (parsed.kind === "mobile_app") {
    return parsed.family === "discord_android" ? "discord-android" : "discord-ios";
  }
  if (parsed.kind === "desktop") {
    const family = parsed.family === "discord_phoenix" ? "phoenix" : "desktop";
    return `discord-${family}-stable-${parsed.platform}`;
  }
  switch (parsed.family) {
    case "chrome":
      return `chrome-${parsed.platform}`;
    case "edge":
      return `edge-${parsed.platform}`;
    case "firefox":
      return parsed.platform === "ios" ? "firefox-ios" : `firefox-${parsed.platform}`;
    case "safari":
      return `safari-${parsed.platform}`;
    case "opera":
      return `opera-${parsed.platform}`;
    case "samsung_internet":
      return "samsung-internet-android";
    case "chromium":
      return `chromium-${parsed.platform}`;
    default:
      return "";
  }
}

export function profileFromUserAgent(userAgent) {
  const ua = String(userAgent || "").trim();
  if (!ua) {
    throw new UserAgentError("UNSUPPORTED_USER_AGENT", "user_agent is empty");
  }
  const parsed = parseUserAgent(ua);
  if (!parsed) {
    throw new UserAgentError(
      "UNSUPPORTED_USER_AGENT",
      "Could not derive a profile from user_agent; pass a matching profile explicitly",
    );
  }
  const baseId = baseProfileIdFor(parsed);
  const base = baseId ? PROFILES[baseId] : undefined;
  if (!base) {
    throw new UserAgentError(
      "UNSUPPORTED_USER_AGENT",
      "No base profile exists for this user_agent; pass a matching profile explicitly",
    );
  }
  return applyUserAgentToProfile(base, ua);
}
