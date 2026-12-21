/**
 * Stateful Discord client identity for the Cloudflare Worker API.
 * Mirrors discord_identity/identity.py.
 */

import { ALIASES, PROFILES } from "./profiles.js";
import {
  acceptLanguageFor,
  buildSuperProperties,
  compactJson,
  discordLocaleFor,
  encodeSuperProperties,
  generateDeviceVendorId,
  generateLaunchSignature,
  generateMobileLaunchSignature,
  normalizeLocale,
} from "./properties.js";

export const HEARTBEAT_SESSION_TTL = 30 * 60;

export class ProfileNotFoundError extends Error {
  constructor() {
    super("Unknown profile");
    this.name = "ProfileNotFoundError";
    this.status = 404;
    this.code = "PROFILE_NOT_FOUND";
  }
}

export function listProfiles() {
  return Object.values(PROFILES);
}

export function listAliases() {
  return { ...ALIASES };
}

export function getProfile(profileId) {
  const key = String(profileId || "").trim().toLowerCase();
  const resolved = ALIASES[key] || key;
  const profile = PROFILES[resolved];
  if (!profile) throw new ProfileNotFoundError(profileId);
  return profile;
}

export function localTimezone() {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  } catch {
    return "UTC";
  }
}

export function normalizeCookies(value) {
  if (!value) return "";
  if (typeof value === "string") return value.trim().replace(/;+$/, "");
  if (Array.isArray(value)) {
    return value
      .filter((item) => item && item.length >= 2 && item[0])
      .map(([key, val]) => `${key}=${val}`)
      .join("; ");
  }
  if (typeof value === "object") {
    return Object.entries(value)
      .filter(([key]) => key)
      .map(([key, val]) => `${key}=${val}`)
      .join("; ");
  }
  return String(value);
}

function normalizeInitializationTimestamp(value) {
  if (value === undefined || value === null) return Date.now();
  if (typeof value === "number" && Number.isFinite(value)) return Math.trunc(value);
  if (value instanceof Date) return value.getTime();
  const parsed = Date.parse(String(value));
  return Number.isFinite(parsed) ? parsed : Date.now();
}

export function profileSummary(profile) {
  return {
    id: profile.id,
    kind: profile.kind,
    family: profile.family,
    platform: profile.platform,
    channel: profile.channel,
    browser: profile.browser,
    browser_version: profile.browser_version,
    client_version: profile.client_version,
    client_build_number: profile.client_build_number,
    os_name: profile.os_name,
    os_version: profile.os_version,
    user_agent: profile.user_agent,
    tls_impersonate: profile.tls_impersonate,
    experimental: profile.experimental,
  };
}

export function describeProfile(profile) {
  return {
    id: profile.id,
    kind: profile.kind,
    family: profile.family,
    platform: profile.platform,
    channel: profile.channel,
    experimental: profile.experimental,
    user_agent: profile.user_agent,
    browser: profile.browser,
    browser_version: profile.browser_version,
    client_version: profile.client_version,
    client_build_number: profile.client_build_number,
    native_build_number: profile.native_build_number ?? null,
    os: profile.os_name,
    os_version: profile.os_version,
    tls_impersonate: profile.tls_impersonate,
    notes: profile.notes,
    source_urls: [...(profile.source_urls || [])],
  };
}

export class Identity {
  constructor(profile, options = {}) {
    this.profile = typeof profile === "string" ? getProfile(profile) : profile;
    this.locale = normalizeLocale(options.locale || this.profile.locale);
    this.timezone = options.timezone || this.profile.timezone || localTimezone();
    this.appState = options.app_state || this.profile.default_app_state;
    this.launchId = options.launch_id || crypto.randomUUID();
    if (options.launch_signature) {
      this.launchSignature = options.launch_signature;
    } else if (this.profile.kind === "mobile_app") {
      this.launchSignature = generateMobileLaunchSignature();
    } else {
      this.launchSignature = generateLaunchSignature();
    }
    this.heartbeatSessionId = options.heartbeat_session_id || crypto.randomUUID();
    const heartbeatTtl = Number(options.heartbeat_ttl ?? HEARTBEAT_SESSION_TTL);
    this.heartbeatTtl =
      Number.isFinite(heartbeatTtl) && heartbeatTtl > 0
        ? heartbeatTtl
        : HEARTBEAT_SESSION_TTL;
    this.heartbeatRotatedAt = Date.now();
    this.initializationTimestamp = normalizeInitializationTimestamp(
      options.initialization_timestamp,
    );
    this.installationId = options.installation_id || "";
    this.fingerprint = options.fingerprint || "";
    this.cookies = normalizeCookies(options.cookies);
    this.xspOverrides =
      options.xsp && typeof options.xsp === "object" ? { ...options.xsp } : null;
    this.deviceVendorId = options.device_vendor_id || this.profile.device_vendor_id;
    if (this.profile.kind === "mobile_app" && !this.deviceVendorId) {
      this.deviceVendorId = generateDeviceVendorId(this.profile);
    }
    if (this.xspOverrides) {
      const overrides = this.xspOverrides;
      if (typeof overrides.client_launch_id === "string" && overrides.client_launch_id) {
        this.launchId = overrides.client_launch_id;
      }
      if (typeof overrides.launch_signature === "string" && overrides.launch_signature) {
        this.launchSignature = overrides.launch_signature;
      }
      if (
        typeof overrides.client_heartbeat_session_id === "string" &&
        overrides.client_heartbeat_session_id
      ) {
        this.heartbeatSessionId = overrides.client_heartbeat_session_id;
      }
      if (typeof overrides.client_app_state === "string" && overrides.client_app_state) {
        this.appState = overrides.client_app_state;
      }
      if (typeof overrides.system_locale === "string" && overrides.system_locale) {
        this.locale = normalizeLocale(overrides.system_locale);
      }
      if (typeof overrides.device_vendor_id === "string" && overrides.device_vendor_id) {
        this.deviceVendorId = overrides.device_vendor_id;
      }
    }
  }

  rotateHeartbeatIfNeeded({ force = false, now = Date.now() } = {}) {
    if (force || (now - this.heartbeatRotatedAt) / 1000 >= this.heartbeatTtl) {
      this.heartbeatSessionId = crypto.randomUUID();
      this.heartbeatRotatedAt = now;
      return true;
    }
    return false;
  }

  superProperties() {
    this.rotateHeartbeatIfNeeded();
    const props = buildSuperProperties(this.profile, {
      launch_id: this.launchId,
      launch_signature: this.launchSignature,
      heartbeat_session_id: this.heartbeatSessionId,
      app_state: this.appState,
      device_vendor_id: this.deviceVendorId,
      locale: this.locale,
    });
    if (this.xspOverrides) Object.assign(props, this.xspOverrides);
    return props;
  }

  encodedSuperProperties() {
    return encodeSuperProperties(this.superProperties());
  }

  gatewayProperties() {
    const props = this.superProperties();
    Object.assign(props, this.profile.extra_gateway_properties || {});
    if (this.installationId) props.installation_id = this.installationId;
    return props;
  }

  restHeaders(token, options = {}) {
    const p = this.profile;
    const includeCookies = options.include_cookies ?? true;
    const includeFingerprint = options.include_fingerprint ?? true;
    const jsonBody = options.json_body ?? false;
    const headers = {};
    if (p.uses_client_hints) Object.assign(headers, p.client_hints);
    headers.Accept = "*/*";
    headers["Accept-Language"] = acceptLanguageFor(this.locale);
    headers["Accept-Encoding"] = p.accept_encoding;
    if (p.browser_like) {
      headers.Origin = "https://discord.com";
      headers.Referer = "https://discord.com/channels/@me";
      headers["Sec-Fetch-Dest"] = "empty";
      headers["Sec-Fetch-Mode"] = "cors";
      headers["Sec-Fetch-Site"] = "same-origin";
    }
    headers["User-Agent"] = p.user_agent;
    headers["X-Discord-Locale"] = discordLocaleFor(this.locale);
    if (p.uses_timezone) headers["X-Discord-Timezone"] = this.timezone;
    if (p.uses_debug_options) headers["X-Debug-Options"] = "bugReporterEnabled";
    headers["X-Super-Properties"] = this.encodedSuperProperties();
    if (includeFingerprint && p.uses_fingerprint && this.fingerprint) {
      headers["X-Fingerprint"] = this.fingerprint;
    }
    if (this.installationId) headers["X-Installation-ID"] = this.installationId;
    if (includeCookies && p.uses_cookies && this.cookies) headers.Cookie = this.cookies;
    if (token) headers.Authorization = token;
    if (jsonBody) headers["Content-Type"] = "application/json";
    if (options.extra_headers) {
      for (const [key, value] of Object.entries(options.extra_headers)) {
        if (value !== null && value !== undefined) headers[key] = String(value);
      }
    }
    return headers;
  }

  unauthenticatedHeaders(options = {}) {
    return this.restHeaders(null, {
      include_cookies: options.include_cookies ?? true,
      include_fingerprint: true,
      json_body: options.json_body ?? false,
    });
  }

  gatewayUrl(options = {}) {
    const opts = options && typeof options === "object" ? options : {};
    const compress =
      typeof options === "boolean"
        ? options
        : opts.transport_compression ?? this.profile.transport_compression;
    let url = "wss://gateway.discord.gg/?v=9&encoding=json";
    if (compress) url += "&compress=zstd-stream";
    return url;
  }

  gatewayConnectHeaders() {
    const p = this.profile;
    const headers = {};
    if (p.uses_client_hints) Object.assign(headers, p.client_hints);
    headers.Accept = "*/*";
    headers["Accept-Language"] = acceptLanguageFor(this.locale);
    headers["Accept-Encoding"] = p.accept_encoding;
    if (p.browser_like) {
      headers.Origin = "https://discord.com";
      headers["Sec-Fetch-Dest"] = "websocket";
      headers["Sec-Fetch-Mode"] = "websocket";
      headers["Sec-Fetch-Site"] = "cross-site";
    }
    headers["Cache-Control"] = "no-cache";
    headers.Pragma = "no-cache";
    headers["User-Agent"] = p.user_agent;
    headers["Sec-WebSocket-Extensions"] = "permessage-deflate; client_max_window_bits";
    return headers;
  }

  gatewayIdentify(token, options = {}) {
    const props = this.superProperties();
    Object.assign(props, this.profile.extra_gateway_properties || {});
    if (options.include_installation !== false && this.installationId) {
      props.installation_id = this.installationId;
    }
    const presence = options.presence ?? {
      status: "unknown",
      since: 0,
      activities: [],
      afk: Boolean(this.profile.presence_afk),
    };
    const compress = options.compress ?? !this.profile.transport_compression;
    const qosToken =
      options.qos_token !== undefined ? options.qos_token : this.profile.qos_token;
    const state = { guild_versions: {} };
    Object.assign(state, this.profile.gateway_client_state || {});
    if (options.client_state) Object.assign(state, options.client_state);
    const payload = {
      op: 2,
      d: {
        token,
        capabilities: options.capabilities ?? this.profile.capabilities,
        properties: props,
        presence: { ...presence },
        compress: Boolean(compress),
        client_state: state,
      },
    };
    if (qosToken !== null && qosToken !== undefined) payload.d.qos_token = qosToken;
    return payload;
  }

  gatewayIdentifyJson(token, options = {}) {
    return compactJson(this.gatewayIdentify(token, options));
  }

  qosHeartbeatPayload(sequence = 0, options = {}) {
    const rawVersion = options.version ?? this.profile.qos_heartbeat_version;
    const numericVersion = Number(rawVersion);
    const version = Number.isFinite(numericVersion) ? numericVersion : rawVersion;
    return {
      op: 40,
      d: {
        qos: {
          ver: version,
          active: options.active ?? true,
          reasons: [...(options.reasons ?? ["foregrounded"])],
        },
        seq: sequence,
      },
    };
  }

  timeSpentPayload() {
    return {
      op: 41,
      d: {
        initialization_timestamp: Math.trunc(this.initializationTimestamp),
        session_id: this.heartbeatSessionId,
        client_launch_id: this.launchId,
      },
    };
  }

  describe() {
    return describeProfile(this.profile);
  }
}
