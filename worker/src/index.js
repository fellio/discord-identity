/**
 * Public, token-free Discord identity/properties API for Cloudflare Workers.
 *
 * This Worker never accepts Discord tokens or cookies. It returns coherent
 * headers/properties without Authorization or Cookie; callers add credentials
 * locally if needed.
 */

import {
  Identity,
  ProfileNotFoundError,
  describeProfile,
  getProfile,
  listAliases,
  listProfiles,
  profileSummary,
} from "./identity.js";
import { encodeSuperProperties } from "./properties.js";
import { LANDING_HTML } from "./landing.js";
import { buildTlsInfo } from "./tls.js";
import {
  UserAgentError,
  applyUserAgentToProfile,
  profileFromUserAgent,
} from "./useragent.js";

const MAX_BODY_BYTES = 16 * 1024;
const MAX_XSP_BYTES = 8 * 1024;
const APP_STATES = new Set(["focused", "unfocused", "active", "inactive"]);
const KINDS = new Set(["web", "desktop", "mobile_app"]);
const FORBIDDEN_FIELDS = new Set([
  "token",
  "authorization",
  "cookie",
  "cookies",
  "auth_token",
  "access_token",
  "handoff_token",
  "refresh_token",
  "session_token",
]);
const FORBIDDEN_XSP_KEYS = new Set(["__proto__", "prototype", "constructor"]);
const STRING_FIELDS = {
  locale: 64,
  timezone: 64,
  launch_id: 128,
  launch_signature: 128,
  heartbeat_session_id: 128,
  device_vendor_id: 128,
  installation_id: 128,
  fingerprint: 512,
  user_agent: 1024,
  tls_impersonate: 64,
};
const OPTION_FIELDS = new Set([
  "profile",
  ...Object.keys(STRING_FIELDS),
  "app_state",
  "initialization_timestamp",
  "xsp",
  "super_properties",
  "xsp_b64",
]);

const PLATFORM_ORDER = ["windows", "macos", "linux", "android", "ios"];
const PLATFORM_ALIASES = {
  windows: "windows",
  win: "windows",
  win32: "windows",
  win64: "windows",
  macos: "macos",
  mac: "macos",
  osx: "macos",
  darwin: "macos",
  macosx: "macos",
  "mac os x": "macos",
  linux: "linux",
  android: "android",
  ios: "ios",
  iphone: "ios",
  ipad: "ios",
};

function normalizePlatform(value) {
  if (value === null || value === undefined) return "";
  const raw = String(value).trim().toLowerCase();
  if (!raw) return "";
  return PLATFORM_ALIASES[raw] || raw;
}

function profileFacets() {
  const profiles = listProfiles();
  const platforms = {};
  const kinds = {};
  const families = {};
  for (const profile of profiles) {
    platforms[profile.platform] = (platforms[profile.platform] || 0) + 1;
    kinds[profile.kind] = (kinds[profile.kind] || 0) + 1;
    families[profile.family] = (families[profile.family] || 0) + 1;
  }
  return { platforms, kinds, families };
}

function platformSummaries() {
  const profiles = listProfiles();
  const grouped = new Map();
  for (const profile of profiles) {
    if (!grouped.has(profile.platform)) {
      grouped.set(profile.platform, {
        id: profile.platform,
        count: 0,
        kinds: {},
        families: [],
        profiles: [],
        examples: {},
      });
    }
    const entry = grouped.get(profile.platform);
    entry.count += 1;
    entry.kinds[profile.kind] = (entry.kinds[profile.kind] || 0) + 1;
    if (!entry.families.includes(profile.family)) entry.families.push(profile.family);
    entry.profiles.push(profile.id);
    if (!entry.examples[profile.kind]) entry.examples[profile.kind] = profile.id;
  }
  const order = [
    ...PLATFORM_ORDER.filter((platform) => grouped.has(platform)),
    ...[...grouped.keys()].filter((platform) => !PLATFORM_ORDER.includes(platform)).sort(),
  ];
  return order.map((platform) => {
    const entry = grouped.get(platform);
    entry.families.sort();
    entry.profiles.sort();
    return entry;
  });
}

const CORS_HEADERS = {
  "access-control-allow-origin": "*",
  "access-control-allow-methods": "GET, POST, OPTIONS",
  "access-control-allow-headers": "content-type",
  "access-control-max-age": "86400",
};

class HttpError extends Error {
  constructor(status, code, message, details) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

function jsonResponse(data, { status = 200, headers = {} } = {}) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": "no-store",
      "x-content-type-options": "nosniff",
      ...CORS_HEADERS,
      ...headers,
    },
  });
}

function htmlResponse(html) {
  return new Response(html, {
    status: 200,
    headers: {
      "content-type": "text/html; charset=utf-8",
      "cache-control": "public, max-age=300",
      "x-content-type-options": "nosniff",
      "referrer-policy": "strict-origin-when-cross-origin",
      "content-security-policy":
        "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    },
  });
}

function errorResponse(status, code, message, details) {
  const body = { error: code, message };
  if (details !== undefined) body.details = details;
  return jsonResponse(body, { status });
}

function methodNotAllowed(allow) {
  return errorResponse(405, "method_not_allowed", "Method not allowed", { allow });
}

function isPlainObject(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function decodeBase64Json(value) {
  const binary = atob(value);
  const bytes = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) {
    bytes[index] = binary.charCodeAt(index);
  }
  return JSON.parse(new TextDecoder().decode(bytes));
}

function sanitizeXspObject(value, fieldName) {
  const out = {};
  for (const [key, item] of Object.entries(value)) {
    if (FORBIDDEN_XSP_KEYS.has(key)) {
      throw new HttpError(400, "invalid_option", `${fieldName} contains a forbidden key`);
    }
    out[key] = item;
  }
  return out;
}

async function readBody(request) {
  const text = await request.text();
  if (new TextEncoder().encode(text).length > MAX_BODY_BYTES) {
    throw new HttpError(413, "body_too_large", "Request body is too large");
  }
  if (!text.trim()) return {};
  let data;
  try {
    data = JSON.parse(text);
  } catch {
    throw new HttpError(400, "invalid_json", "Request body must be valid JSON");
  }
  if (!isPlainObject(data)) {
    throw new HttpError(400, "invalid_body", "Request body must be a JSON object");
  }
  return data;
}

function collectInput(request, url, body) {
  const raw = {};
  if (body) {
    Object.assign(raw, body);
  } else {
    for (const [key, value] of url.searchParams.entries()) {
      raw[key] = value;
    }
  }
  return raw;
}

function validateOptions(raw) {
  for (const key of Object.keys(raw)) {
    const lower = key.toLowerCase();
    if (FORBIDDEN_FIELDS.has(lower)) {
      throw new HttpError(
        400,
        "tokens_not_accepted",
        "This API does not accept Discord tokens or cookies; add Authorization/Cookie locally",
      );
    }
  }
  for (const key of Object.keys(raw)) {
    if (!OPTION_FIELDS.has(key)) {
      throw new HttpError(400, "unsupported_option", `Unsupported option: ${key}`);
    }
  }

  const options = {};
  for (const [field, maxLength] of Object.entries(STRING_FIELDS)) {
    const value = raw[field];
    if (value === undefined || value === null || value === "") continue;
    if (typeof value !== "string") {
      throw new HttpError(400, "invalid_option", `${field} must be a string`);
    }
    if (value.length > maxLength) {
      throw new HttpError(400, "invalid_option", `${field} is too long`);
    }
    if (/[\r\n\0]/.test(value)) {
      throw new HttpError(400, "invalid_option", `${field} contains invalid characters`);
    }
    options[field] = value;
  }

  const appState = raw.app_state;
  if (appState !== undefined && appState !== null && appState !== "") {
    if (typeof appState !== "string" || !APP_STATES.has(appState)) {
      throw new HttpError(
        400,
        "invalid_option",
        "app_state must be one of focused, unfocused, active, inactive",
      );
    }
    options.app_state = appState;
  }

  const timestamp = raw.initialization_timestamp;
  if (timestamp !== undefined && timestamp !== null && timestamp !== "") {
    const value = typeof timestamp === "number" ? timestamp : Number(timestamp);
    if (!Number.isFinite(value) || value <= 0 || value > 4102444800000) {
      throw new HttpError(
        400,
        "invalid_option",
        "initialization_timestamp must be a Unix timestamp in milliseconds",
      );
    }
    options.initialization_timestamp = Math.trunc(value);
  }

  let xsp = {};
  if (raw.xsp_b64 !== undefined && raw.xsp_b64 !== null && raw.xsp_b64 !== "") {
    if (typeof raw.xsp_b64 !== "string") {
      throw new HttpError(400, "invalid_option", "xsp_b64 must be a base64 string");
    }
    let decoded;
    try {
      decoded = decodeBase64Json(raw.xsp_b64);
    } catch {
      throw new HttpError(
        400,
        "invalid_option",
        "xsp_b64 must be base64-encoded JSON",
      );
    }
    if (!isPlainObject(decoded)) {
      throw new HttpError(400, "invalid_option", "xsp_b64 must decode to a JSON object");
    }
    xsp = { ...xsp, ...sanitizeXspObject(decoded, "xsp_b64") };
  }
  for (const field of ["super_properties", "xsp"]) {
    const value = raw[field];
    if (value === undefined || value === null || value === "") continue;
    let parsed = value;
    if (typeof value === "string") {
      try {
        parsed = JSON.parse(value);
      } catch {
        throw new HttpError(
          400,
          "invalid_option",
          `${field} must be a JSON object or JSON string`,
        );
      }
    }
    if (!isPlainObject(parsed)) {
      throw new HttpError(400, "invalid_option", `${field} must be a JSON object`);
    }
    xsp = { ...xsp, ...sanitizeXspObject(parsed, field) };
  }
  if (Object.keys(xsp).length > 0) {
    if (
      xsp.browser_user_agent !== undefined &&
      xsp.browser_user_agent !== null &&
      typeof xsp.browser_user_agent !== "string"
    ) {
      throw new HttpError(
        400,
        "invalid_option",
        "xsp.browser_user_agent must be a string",
      );
    }
    if (JSON.stringify(xsp).length > MAX_XSP_BYTES) {
      throw new HttpError(400, "invalid_option", "xsp is too large");
    }
    options.xsp = xsp;
  }

  return options;
}

function requestedProfileId(pathProfile, raw) {
  if (pathProfile !== undefined) {
    const trimmed = pathProfile.trim();
    if (!trimmed) return "";
    if (trimmed.length > 80) {
      throw new HttpError(400, "invalid_profile", "Profile id is too long");
    }
    return trimmed;
  }
  const value = raw.profile;
  if (value === undefined || value === null || value === "") return "";
  if (typeof value !== "string") {
    throw new HttpError(400, "invalid_profile", "profile must be a string");
  }
  const trimmed = value.trim();
  if (trimmed.length > 80) {
    throw new HttpError(400, "invalid_profile", "Profile id is too long");
  }
  return trimmed;
}

function buildMetadata(profile, extra = {}) {
  return {
    source: "discord-identity-api",
    profile_id: profile.id,
    token_required: false,
    accepts_tokens_or_cookies: false,
    authorization_included: false,
    cookie_included: false,
    note: "Add Authorization and Cookie headers locally; this API never accepts or returns them.",
    ...extra,
  };
}

function buildPropertiesResponse(profile, identity, metadataExtra = {}) {
  const properties = identity.superProperties();
  return {
    profile: describeProfile(profile),
    properties,
    encoded: encodeSuperProperties(properties),
    extra_gateway_properties: profile.extra_gateway_properties || {},
    headers: identity.restHeaders(null, {
      include_cookies: false,
      include_fingerprint: true,
      json_body: true,
    }),
    gateway_headers: identity.gatewayConnectHeaders(),
    tls_impersonate: profile.tls_impersonate,
    tls: buildTlsInfo(profile),
    metadata: buildMetadata(profile, metadataExtra),
  };
}

function buildIdentityResponse(profile, identity, metadataExtra = {}) {
  const properties = identity.superProperties();
  const encoded = encodeSuperProperties(properties);
  const headers = identity.restHeaders(null, {
    include_cookies: false,
    include_fingerprint: true,
    json_body: true,
  });
  const identify = identity.gatewayIdentify(undefined);
  delete identify.d.token;
  return {
    profile: describeProfile(profile),
    identity: {
      locale: identity.locale,
      timezone: identity.timezone,
      app_state: identity.appState,
      client_launch_id: identity.launchId,
      launch_signature: identity.launchSignature,
      client_heartbeat_session_id: identity.heartbeatSessionId,
      device_vendor_id: identity.deviceVendorId,
      installation_id: identity.installationId,
      fingerprint: identity.fingerprint,
      initialization_timestamp: identity.initializationTimestamp,
    },
    properties,
    encoded,
    headers,
    gateway: {
      url: identity.gatewayUrl(),
      headers: identity.gatewayConnectHeaders(),
      identify,
      qos_heartbeat: identity.qosHeartbeatPayload(),
      time_spent: identity.timeSpentPayload(),
    },
    tls_impersonate: profile.tls_impersonate,
    tls: buildTlsInfo(profile),
    extra_gateway_properties: profile.extra_gateway_properties || {},
    metadata: buildMetadata(profile, metadataExtra),
  };
}

function buildIdentity(requestedProfile, raw) {
  const options = validateOptions(raw);
  const xspUa =
    options.xsp && typeof options.xsp.browser_user_agent === "string"
      ? options.xsp.browser_user_agent
      : "";
  const ua = options.user_agent || xspUa;
  let profile;
  let derived = false;
  if (requestedProfile) {
    profile = getProfile(requestedProfile);
    if (ua) profile = applyUserAgentToProfile(profile, ua);
  } else if (ua) {
    profile = profileFromUserAgent(ua);
    derived = true;
  } else {
    throw new HttpError(
      400,
      "profile_required",
      "A profile id/alias or user_agent is required",
    );
  }
  if (options.tls_impersonate) {
    profile = { ...profile, tls_impersonate: options.tls_impersonate };
  }
  const identity = new Identity(profile, options);
  return {
    profile,
    identity,
    options,
    derived,
    uaOverridden: Boolean(ua),
  };
}

function rootDocument(url) {
  const base = `${url.protocol}//${url.host}/api`;
  return {
    name: "discord-identity-api",
    version: "1",
    base_url: base,
    description:
      "Public, token-free Discord client identity/properties API. No API key, Discord token, or cookie is required.",
    token_required: false,
    accepts_tokens_or_cookies: false,
    endpoints: {
      health: "GET /api/v1/health",
      platforms: "GET /api/v1/platforms; GET /api/v1/platforms/:platform",
      profiles: "GET /api/v1/profiles?kind=&platform=&family=",
      profile: "GET /api/v1/profiles/:profile",
      tls: "GET /api/v1/tls/:profile",
      properties:
        "GET|POST /api/v1/properties/:profile (alias: /api/v2/properties/:profile); also GET|POST /api/v1/properties",
      identity:
        "GET|POST /api/v1/identity/:profile; also GET|POST /api/v1/identity with ?profile= or body.profile",
    },
    platforms: platformSummaries().map((entry) => entry.id),
    options: [
      "locale",
      "timezone",
      "app_state",
      "launch_id",
      "launch_signature",
      "heartbeat_session_id",
      "device_vendor_id",
      "installation_id",
      "fingerprint",
      "initialization_timestamp",
      "user_agent",
      "xsp",
      "super_properties",
      "xsp_b64",
      "tls_impersonate",
    ],
    examples: {
      identity: `${base}/v1/identity/chrome-windows`,
      identity_windows: `${base}/v1/identity/chrome-windows`,
      identity_macos: `${base}/v1/identity/chrome-macos`,
      identity_linux: `${base}/v1/identity/chrome-linux`,
      identity_android: `${base}/v1/identity/chrome-android`,
      identity_ios: `${base}/v1/identity/safari-ios`,
      properties: `${base}/v1/properties/discord-desktop-stable-windows`,
      properties_macos: `${base}/v1/properties/discord-desktop-stable-macos`,
      properties_linux: `${base}/v1/properties/discord-desktop-stable-linux`,
      platforms: `${base}/v1/platforms`,
      profiles: `${base}/v1/profiles?kind=desktop`,
      profiles_linux: `${base}/v1/profiles?platform=linux`,
      profiles_macos: `${base}/v1/profiles?platform=macos`,
      custom_ua: `${base}/v1/identity?user_agent=${encodeURIComponent(
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36",
      )}`,
    },
    notes: [
      "Authorization and Cookie headers are never returned.",
      "Discord tokens and cookies are rejected by this API.",
      "Reuse the returned identity fields across requests for one coherent session.",
      "Omit profile and pass user_agent to derive a matching profile; xsp/super_properties/xsp_b64 override X-Super-Properties fields.",
      "Platforms: windows, macos, linux, android, ios (platform filter accepts aliases such as mac/osx/darwin, win, iphone/ipad).",
    ],
  };
}

async function handle(request) {
  const url = new URL(request.url);
  if (request.method === "OPTIONS") {
    return new Response(null, { status: 204, headers: CORS_HEADERS });
  }
  if (request.method !== "GET" && request.method !== "POST") {
    return methodNotAllowed("GET, POST, OPTIONS");
  }

  let segments = url.pathname.split("/").filter(Boolean);
  const isGet = request.method === "GET";

  if (segments.length === 0) {
    if (!isGet) return methodNotAllowed("GET, OPTIONS");
    return htmlResponse(LANDING_HTML);
  }
  if (segments[0] === "v1") {
    const target = `${url.origin}/api${url.pathname}${url.search}`;
    return new Response(null, {
      status: 308,
      headers: { location: target },
    });
  }
  if (segments[0] === "docs" && segments.length === 1) {
    if (!isGet) return methodNotAllowed("GET, OPTIONS");
    return new Response(null, { status: 302, headers: { location: "/" } });
  }
  if (segments[0] !== "api") {
    return errorResponse(404, "not_found", "Not found");
  }
  if (segments.length === 1) {
    if (!isGet) return methodNotAllowed("GET, OPTIONS");
    return jsonResponse(rootDocument(url));
  }
  segments = segments.slice(1);

  if (segments.length === 1 && segments[0] === "v1") {
    if (!isGet) return methodNotAllowed("GET, OPTIONS");
    return jsonResponse(rootDocument(url));
  }
  if (segments.length === 2 && segments[0] === "v1" && segments[1] === "health") {
    if (!isGet) return methodNotAllowed("GET, OPTIONS");
    return jsonResponse({ ok: true, service: "discord-identity-api", version: "1" });
  }
  if (segments[0] === "v1" && segments[1] === "platforms") {
    if (!isGet) return methodNotAllowed("GET, OPTIONS");
    const platforms = platformSummaries();
    if (segments.length === 2) {
      const raw = url.searchParams.get("platform");
      if (!raw) {
        return jsonResponse({
          count: platforms.length,
          total: listProfiles().length,
          platforms,
        });
      }
      const platformId = normalizePlatform(raw);
      const match = platforms.find((entry) => entry.id === platformId);
      if (!match) {
        throw new HttpError(
          400,
          "invalid_filter",
          `Unknown platform ${raw}; available: ${platforms.map((entry) => entry.id).join(", ")}`,
          { available: platforms.map((entry) => entry.id) },
        );
      }
      return jsonResponse({
        platform: match,
        profiles: listProfiles()
          .filter((profile) => profile.platform === match.id)
          .map(profileSummary),
      });
    }
    if (segments.length === 3) {
      const raw = segments[2];
      const platformId = normalizePlatform(raw);
      const match = platforms.find((entry) => entry.id === platformId);
      if (!match) {
        throw new HttpError(
          400,
          "invalid_filter",
          `Unknown platform ${raw}; available: ${platforms.map((entry) => entry.id).join(", ")}`,
          { available: platforms.map((entry) => entry.id) },
        );
      }
      return jsonResponse({
        platform: match,
        profiles: listProfiles()
          .filter((profile) => profile.platform === match.id)
          .map(profileSummary),
      });
    }
    return errorResponse(404, "not_found", "Not found");
  }
  if (segments[0] === "v1" && segments[1] === "profiles") {
    if (!isGet) return methodNotAllowed("GET, OPTIONS");
    if (segments.length === 2) {
      const kind = url.searchParams.get("kind");
      const rawPlatform = url.searchParams.get("platform");
      const platform = normalizePlatform(rawPlatform);
      const family = url.searchParams.get("family");
      const facets = profileFacets();
      if (kind && !KINDS.has(kind)) {
        throw new HttpError(400, "invalid_filter", "kind must be web, desktop, or mobile_app");
      }
      if (platform && !facets.platforms[platform]) {
        throw new HttpError(
          400,
          "invalid_filter",
          `platform must be one of: ${Object.keys(facets.platforms).join(", ")}`,
          { available: Object.keys(facets.platforms) },
        );
      }
      if (family && !facets.families[family]) {
        throw new HttpError(
          400,
          "invalid_filter",
          `family must be one of: ${Object.keys(facets.families).sort().join(", ")}`,
          { available: Object.keys(facets.families).sort() },
        );
      }
      const allProfiles = listProfiles();
      const profiles = allProfiles.filter(
        (profile) =>
          (!kind || profile.kind === kind) &&
          (!platform || profile.platform === platform) &&
          (!family || profile.family === family),
      );
      return jsonResponse({
        count: profiles.length,
        total: allProfiles.length,
        filters: {
          kind: kind || null,
          platform: platform || null,
          family: family || null,
        },
        facets,
        profiles: profiles.map(profileSummary),
        aliases: listAliases(),
      });
    }
    if (segments.length === 3) {
      const profile = getProfile(segments[2]);
      const aliases = Object.entries(listAliases())
        .filter(([, target]) => target === profile.id)
        .map(([alias]) => alias);
      return jsonResponse({
        profile,
        describe: describeProfile(profile),
        aliases,
        tls: buildTlsInfo(profile),
      });
    }
    return errorResponse(404, "not_found", "Not found");
  }
  if (segments[0] === "v1" && segments[1] === "tls") {
    if (!isGet) return methodNotAllowed("GET, OPTIONS");
    if (segments.length === 3) {
      const profile = getProfile(segments[2]);
      return jsonResponse({ profile: describeProfile(profile), tls: buildTlsInfo(profile) });
    }
    if (segments.length === 2) {
      const profileId = url.searchParams.get("profile");
      if (!profileId) {
        throw new HttpError(400, "profile_required", "A profile id/alias is required");
      }
      const profile = getProfile(profileId);
      return jsonResponse({ profile: describeProfile(profile), tls: buildTlsInfo(profile) });
    }
    return errorResponse(404, "not_found", "Not found");
  }

  const isProperties =
    (segments[0] === "v1" && segments[1] === "properties") ||
    (segments[0] === "v2" && segments[1] === "properties");
  const isIdentity = segments[0] === "v1" && segments[1] === "identity";
  if (isProperties || isIdentity) {
    const body = request.method === "POST" ? await readBody(request) : null;
    const baseIndex = 2;
    if (segments.length > baseIndex + 1) {
      return errorResponse(404, "not_found", "Not found");
    }
    const pathProfile = segments.length === baseIndex + 1 ? segments[baseIndex] : undefined;
    const raw = collectInput(request, url, body);
    const requestedProfile = requestedProfileId(pathProfile, raw);
    const built = buildIdentity(requestedProfile, raw);
    const metadataExtra = {
      profile_source: built.derived ? "user_agent" : "requested",
      user_agent_overridden: built.uaOverridden,
      xsp_overridden: Boolean(built.options.xsp),
    };
    return jsonResponse(
      isProperties
        ? buildPropertiesResponse(built.profile, built.identity, metadataExtra)
        : buildIdentityResponse(built.profile, built.identity, metadataExtra),
    );
  }

  return errorResponse(404, "not_found", "Not found");
}

export default {
  async fetch(request) {
    try {
      return await handle(request);
    } catch (error) {
      if (error instanceof HttpError) {
        return errorResponse(error.status, error.code, error.message, error.details);
      }
      if (error instanceof ProfileNotFoundError) {
        return errorResponse(404, error.code, error.message);
      }
      if (error instanceof UserAgentError) {
        return errorResponse(error.status, error.code, error.message);
      }
      return errorResponse(500, "internal_error", "Unexpected server error");
    }
  },
};
