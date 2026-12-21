/**
 * TLS impersonation target metadata for the public API.
 *
 * The Worker itself cannot customize its outbound TLS ClientHello (Cloudflare
 * Workers use Cloudflare's TLS stack). This module exposes the same profile
 * mappings as discord_identity.transport so API callers can configure a local
 * impersonating client (curl_cffi, impit, primp, rnet, wreq, tls_client).
 */

export const TLS_BACKENDS = [
  "curl_cffi",
  "impit",
  "primp",
  "rnet",
  "wreq",
  "tls_client",
];

export const DEFAULT_BACKEND_PRIORITY = [
  "impit",
  "curl_cffi",
  "wreq",
  "primp",
  "rnet",
  "tls_client",
];

const IMPIT_CHROME = [100, 101, 104, 107, 110, 116, 124, 125, 131, 136, 142, 151, 155, 156, 157];
const IMPIT_FIREFOX = [128, 133, 135, 144, 158];

const PRIMP_CHROME = Array.from({ length: 15 }, (_, index) => 144 + index);
const PRIMP_EDGE = Array.from({ length: 15 }, (_, index) => 144 + index);
const PRIMP_FIREFOX = [140, 146, 147, 148, 149, 150, 151, 153];
const PRIMP_OPERA = Array.from({ length: 16 }, (_, index) => 126 + index);
const PRIMP_SAFARI = ["18.5", "26", "26.3", "26.4"];

const WREQ_CHROME = [
  100, 101, 104, 105, 106, 107, 108, 109, 110, 114, 116, 117, 118, 119,
  120, 123, 124, 126, 127, 128, 129, 130, 131, 132, 133, 134, 135, 136,
  137, 138, 139, 140, 141, 142, 143, 144, 145, 146, 147, 148, 149, 150,
  151, 152, 153, 154,
];
const WREQ_EDGE = [101, 122, 127, 131, 134, 135, 136, 137, 138, 139, 140, 141, 142, 143, 144, 145, 146, 147, 148];
const WREQ_FIREFOX = [109, 117, 128, 133, 135, 136, 139, 142, 143, 144, 145, 146, 147, 148, 149, 150, 151, 152];
const WREQ_OPERA = Array.from({ length: 16 }, (_, index) => 116 + index);

const RNET_CHROME = [
  100, 101, 104, 105, 106, 107, 108, 109, 110, 114, 116, 117, 118, 119,
  120, 123, 124, 126, 127, 128, 129, 130, 131, 132, 133, 134, 135, 136,
  137,
];
const RNET_EDGE = [101, 122, 127, 131, 134];
const RNET_FIREFOX = [109, 117, 128, 133, 135, 136, 139];
const RNET_OPERA = [116, 117];

const TLS_CLIENT_CHROME = [
  103, 104, 105, 106, 107, 108, 109, 110, 111, 112, 116, 117, 120, 124,
  131, 133, 144, 146, 150, 152,
];
const TLS_CLIENT_FIREFOX = [102, 104, 105, 106, 108, 110, 117, 120, 123, 132, 133, 135, 147, 148];

function parseTlsTarget(profile) {
  const raw = String(profile.tls_impersonate || "").trim().toLowerCase();
  let match = raw.match(/^chrome(\d+)(_android)?$/);
  if (match) {
    return { family: "chrome", version: Number(match[1]), android: Boolean(match[2]) };
  }
  match = raw.match(/^firefox(\d+)$/);
  if (match) {
    return { family: "firefox", version: Number(match[1]), android: false };
  }
  match = raw.match(/^safari(\d+)(_ios)?$/);
  if (match) {
    return {
      family: match[2] ? "safari_ios" : "safari",
      version: Number(match[1]),
      android: false,
    };
  }
  return { family: "unknown", version: 0, android: false };
}

function nearest(version, available) {
  return available.reduce((best, value) => {
    const bestDistance = Math.abs(best - version);
    const valueDistance = Math.abs(value - version);
    if (valueDistance < bestDistance) return value;
    if (valueDistance === bestDistance && value > best) return value;
    return best;
  }, available[0]);
}

function safariVersionNumber(raw) {
  if (raw >= 100) {
    return Number(`${Math.floor(raw / 10)}.${raw % 10}`);
  }
  return Number(raw);
}

function nearestSafari(version, available) {
  const wanted = safariVersionNumber(version);
  return available.reduce((best, value) => {
    const bestDistance = Math.abs(Number(best) - wanted);
    const valueDistance = Math.abs(Number(value) - wanted);
    if (valueDistance < bestDistance) return value;
    if (valueDistance === bestDistance && Number(value) > Number(best)) return value;
    return best;
  }, available[0]);
}

function impitTarget(profile, { strict = false } = {}) {
  const { family, version, android } = parseTlsTarget(profile);
  if (family === "chrome") {
    if (android && strict) return null;
    return { target: `chrome${nearest(version, IMPIT_CHROME)}` };
  }
  if (family === "firefox") {
    if (strict && profile.platform === "android") return null;
    return { target: `firefox${nearest(version, IMPIT_FIREFOX)}` };
  }
  if (family === "safari_ios") {
    if (strict && profile.kind !== "web") return null;
    return { target: "ios18" };
  }
  return null;
}

function primpTarget(profile) {
  const { family, version } = parseTlsTarget(profile);
  let target;
  let osName = {
    windows: "windows",
    macos: "macos",
    linux: "linux",
    android: "android",
    ios: "ios",
  }[profile.platform];
  if (family === "chrome") {
    if (profile.family === "edge") {
      target = `edge_${nearest(version, PRIMP_EDGE)}`;
    } else if (profile.family === "opera") {
      target = `opera_${nearest(version, PRIMP_OPERA)}`;
    } else {
      target = `chrome_${nearest(version, PRIMP_CHROME)}`;
    }
  } else if (family === "firefox") {
    target = `firefox_${nearest(version, PRIMP_FIREFOX)}`;
  } else if (family === "safari" || family === "safari_ios") {
    target = `safari_${nearestSafari(version, PRIMP_SAFARI)}`;
    if (family === "safari_ios") osName = "ios";
  } else {
    return null;
  }
  return osName ? { target, options: { impersonate_os: osName } } : { target };
}

function wreqTarget(profile) {
  const { family, version } = parseTlsTarget(profile);
  if (family === "chrome") {
    if (profile.family === "edge") return { target: `Edge${nearest(version, WREQ_EDGE)}` };
    if (profile.family === "opera") return { target: `Opera${nearest(version, WREQ_OPERA)}` };
    if (profile.kind === "mobile_app" && profile.platform === "android") {
      return { target: "OkHttp5" };
    }
    return { target: `Chrome${nearest(version, WREQ_CHROME)}` };
  }
  if (family === "firefox") {
    if (profile.kind === "mobile_app" && profile.platform === "android") {
      return { target: "OkHttp5" };
    }
    return { target: `Firefox${nearest(version, WREQ_FIREFOX)}` };
  }
  if (family === "safari_ios") return { target: "SafariIos26_2" };
  if (family === "safari") return { target: "Safari26_4" };
  return null;
}

function rnetTarget(profile) {
  const { family, version } = parseTlsTarget(profile);
  if (family === "chrome") {
    if (profile.family === "edge") return { target: `Edge${nearest(version, RNET_EDGE)}` };
    if (profile.family === "opera") return { target: `Opera${nearest(version, RNET_OPERA)}` };
    if (profile.kind === "mobile_app" && profile.platform === "android") {
      return { target: "OkHttp5" };
    }
    return { target: `Chrome${nearest(version, RNET_CHROME)}` };
  }
  if (family === "firefox") {
    if (profile.kind === "mobile_app" && profile.platform === "android") {
      return { target: "OkHttp5" };
    }
    return { target: `Firefox${nearest(version, RNET_FIREFOX)}` };
  }
  if (family === "safari_ios") return { target: "SafariIos18_1_1" };
  if (family === "safari") return { target: "Safari18_5" };
  return null;
}

function tlsClientTarget(profile) {
  const { family, version } = parseTlsTarget(profile);
  if (family === "chrome") {
    if (profile.family === "brave") return { target: "brave_146" };
    if (profile.family === "opera") return { target: "opera_91" };
    if (profile.kind === "mobile_app" && profile.platform === "android") {
      return { target: "okhttp4_android_13" };
    }
    return { target: `chrome_${nearest(version, TLS_CLIENT_CHROME)}` };
  }
  if (family === "firefox") {
    if (profile.kind === "mobile_app" && profile.platform === "android") {
      return { target: "okhttp4_android_13" };
    }
    return { target: `firefox_${nearest(version, TLS_CLIENT_FIREFOX)}` };
  }
  if (family === "safari_ios") return { target: "safari_ios_26_0" };
  if (family === "safari") return { target: "safari_16_0" };
  return null;
}

export function tlsTargetForBackend(profile, backend, { strict = false } = {}) {
  if (backend === "curl_cffi") {
    return profile.tls_impersonate ? { target: profile.tls_impersonate } : null;
  }
  if (backend === "impit") return impitTarget(profile, { strict });
  if (backend === "primp") return primpTarget(profile);
  if (backend === "rnet") return rnetTarget(profile);
  if (backend === "wreq") return wreqTarget(profile);
  if (backend === "tls_client") return tlsClientTarget(profile);
  return null;
}

export function tlsTargetsForProfile(profile) {
  const backends = {};
  for (const backend of TLS_BACKENDS) {
    backends[backend] = tlsTargetForBackend(profile, backend);
  }
  return backends;
}

export function buildTlsInfo(profile) {
  const backends = tlsTargetsForProfile(profile);
  const impitStrict = impitTarget(profile, { strict: true });
  const recommendedBackend = impitStrict ? "impit" : "curl_cffi";
  const recommended = impitStrict || backends.curl_cffi;
  return {
    profile_target: profile.tls_impersonate,
    recommended_backend: recommendedBackend,
    recommended_target: recommended ? recommended.target : profile.tls_impersonate,
    default_priority: DEFAULT_BACKEND_PRIORITY,
    backends,
    note: "Cloudflare Workers cannot change their outbound TLS fingerprint. Use these targets with the local Python client create_tls_session().",
  };
}
