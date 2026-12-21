/**
 * Landing/documentation page served at https://mee.bar/.
 *
 * The page is self-contained (inline CSS/JS) so the Worker needs no asset
 * bindings. API endpoints live under /api/.
 */
export const LANDING_HTML = `<!doctype html>
<html lang="en" class="dark">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>discord-identity — Discord client identity API</title>
  <meta name="description" content="Public, token-free Discord client identity, X-Super-Properties, and REST/Gateway header API.">
  <meta name="theme-color" content="#5865f2">
  <link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='16' fill='%235865f2'/%3E%3Ctext x='32' y='42' font-family='Arial,sans-serif' font-size='28' font-weight='700' text-anchor='middle' fill='white'%3EDI%3C/text%3E%3C/svg%3E">
  <script>
    try {
      if (localStorage.getItem('mee-theme') === 'light') {
        document.documentElement.classList.remove('dark');
      }
    } catch (e) {}
  </script>
  <style>
    :root {
      --bg: #ffffff;
      --bg-elevated: #f7f8fa;
      --sidebar-bg: #f7f8fa;
      --surface: #f2f3f5;
      --surface-hover: #e9ebee;
      --border: #dfe2e7;
      --border-strong: #c9ced6;
      --text: #1e1f22;
      --text-muted: #5c6068;
      --text-faint: #80848e;
      --accent: #4752c4;
      --accent-strong: #5865f2;
      --accent-soft: rgba(88, 101, 242, 0.12);
      --code-bg: #1e1f22;
      --code-text: #e3e5e8;
      --code-border: #2b2d31;
      --green: #248046;
      --red: #da373c;
      --sidebar-width: 320px;
      --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
      --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
    }
    html.dark {
      --bg: #111214;
      --bg-elevated: #16181b;
      --sidebar-bg: #1b1d21;
      --surface: #1e2024;
      --surface-hover: #282b31;
      --border: #2f3238;
      --border-strong: #3d4149;
      --text: #e8eaed;
      --text-muted: #a3a8b0;
      --text-faint: #7c828c;
      --accent: #7983f5;
      --accent-strong: #5865f2;
      --accent-soft: rgba(88, 101, 242, 0.18);
      --code-bg: #0d0e10;
      --code-text: #e3e5e8;
      --code-border: #2b2d31;
      --green: #23a55a;
      --red: #f23f43;
    }
    * { box-sizing: border-box; }
    html { scroll-behavior: smooth; scroll-padding-top: 28px; }
    body {
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: var(--font-sans);
      line-height: 1.65;
      -webkit-font-smoothing: antialiased;
    }
    a { color: var(--accent); text-decoration: none; }
    a:hover { text-decoration: underline; }
    code, pre { font-family: var(--font-mono); }
    code {
      font-size: 0.88em;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 0.12em 0.38em;
    }
    pre code { background: transparent; border: 0; padding: 0; }
    .progress {
      position: fixed;
      top: 0;
      left: 0;
      height: 3px;
      width: 100%;
      background: linear-gradient(90deg, var(--accent-strong), #8b5cf6);
      transform-origin: 0 50%;
      transform: scaleX(0);
      z-index: 1000;
    }
    .sidebar {
      position: fixed;
      inset: 0 auto 0 0;
      width: var(--sidebar-width);
      background: var(--sidebar-bg);
      border-right: 1px solid var(--border);
      display: flex;
      flex-direction: column;
      z-index: 50;
      transition: transform 0.2s ease;
    }
    .sidebar-head { padding: 22px 24px 12px; }
    .brand { display: flex; align-items: center; gap: 12px; }
    .brand-mark {
      width: 38px;
      height: 38px;
      border-radius: 10px;
      background: linear-gradient(135deg, #5865f2, #8b5cf6);
      color: #fff;
      font-weight: 800;
      display: grid;
      place-items: center;
      font-size: 13px;
      letter-spacing: 0.02em;
      box-shadow: 0 6px 18px rgba(88, 101, 242, 0.35);
    }
    .brand-name { font-weight: 700; font-size: 15px; letter-spacing: -0.01em; }
    .brand-sub { font-size: 11px; color: var(--text-faint); text-transform: uppercase; letter-spacing: 0.08em; }
    .search-wrap { padding: 8px 16px 12px; }
    .search {
      width: 100%;
      background: var(--surface);
      border: 1px solid var(--border);
      color: var(--text);
      border-radius: 8px;
      padding: 9px 12px;
      font-size: 13px;
      outline: none;
    }
    .search:focus { border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }
    .sidebar-nav { flex: 1; overflow-y: auto; padding: 4px 12px 16px; }
    .nav-section {
      padding: 16px 12px 6px;
      font-size: 11px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--text-faint);
    }
    .nav-link {
      display: flex;
      align-items: center;
      gap: 8px;
      padding: 7px 12px;
      margin: 2px 0;
      border-radius: 7px;
      color: var(--text-muted);
      font-size: 13.5px;
      text-decoration: none;
    }
    .nav-link:hover { background: var(--surface-hover); color: var(--text); text-decoration: none; }
    .nav-link.active { background: var(--accent-strong); color: #fff; }
    .nav-link .tag {
      margin-left: auto;
      font-size: 10px;
      font-weight: 700;
      padding: 1px 6px;
      border-radius: 999px;
      background: var(--accent-soft);
      color: var(--accent);
    }
    .nav-link.active .tag { background: rgba(255, 255, 255, 0.18); color: #fff; }
    .sidebar-footer {
      border-top: 1px solid var(--border);
      padding: 14px 20px 18px;
      font-size: 12px;
      color: var(--text-muted);
    }
    .status { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }
    .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--text-faint); }
    .dot.ok { background: var(--green); box-shadow: 0 0 0 3px rgba(35, 165, 90, 0.18); }
    .dot.err { background: var(--red); box-shadow: 0 0 0 3px rgba(242, 63, 67, 0.18); }
    .sidebar-footer a { color: var(--text-muted); }
    .sidebar-footer a:hover { color: var(--accent); }
    .main { margin-left: var(--sidebar-width); min-height: 100vh; }
    .main-inner { max-width: 980px; margin: 0 auto; padding: 26px 48px 80px; }
    .topbar { display: flex; justify-content: flex-end; align-items: center; gap: 8px; margin-bottom: 8px; }
    .icon-btn {
      display: inline-flex;
      align-items: center;
      gap: 7px;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text-muted);
      border-radius: 8px;
      padding: 7px 11px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
    }
    .icon-btn:hover { color: var(--text); border-color: var(--border-strong); }
    .hero { padding: 30px 0 10px; }
    .eyebrow {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      color: var(--accent);
      font-size: 12px;
      font-weight: 700;
      letter-spacing: 0.1em;
      text-transform: uppercase;
    }
    .hero h1 {
      font-size: clamp(36px, 5vw, 56px);
      line-height: 1.06;
      letter-spacing: -0.04em;
      margin: 16px 0 18px;
    }
    .hero h1 .accent {
      background: linear-gradient(90deg, #5865f2, #a78bfa);
      -webkit-background-clip: text;
      background-clip: text;
      color: transparent;
    }
    .lead { font-size: 18px; color: var(--text-muted); max-width: 700px; margin: 0 0 22px; }
    .badges { display: flex; flex-wrap: wrap; gap: 8px; margin: 0 0 24px; }
    .badge {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 4px 10px;
      border-radius: 999px;
      background: var(--surface);
      border: 1px solid var(--border);
      font-size: 12px;
      color: var(--text-muted);
    }
    .badge strong { color: var(--text); }
    .actions { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 28px; }
    .btn {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
      padding: 10px 16px;
      border-radius: 8px;
      border: 1px solid var(--border-strong);
      background: var(--surface);
      color: var(--text);
      font-weight: 600;
      font-size: 14px;
      text-decoration: none;
      transition: transform 0.15s ease, background 0.15s ease;
    }
    .btn:hover { background: var(--surface-hover); text-decoration: none; transform: translateY(-1px); }
    .btn.primary { background: var(--accent-strong); border-color: var(--accent-strong); color: #fff; box-shadow: 0 8px 22px rgba(88, 101, 242, 0.28); }
    .btn.primary:hover { background: #4752c4; }
    .callout {
      border: 1px solid var(--border);
      border-left: 3px solid var(--accent-strong);
      background: var(--surface);
      border-radius: 8px;
      padding: 14px 16px;
      color: var(--text-muted);
      font-size: 14px;
      margin: 18px 0 0;
    }
    .callout strong { color: var(--text); }
    section { padding-top: 26px; }
    h2 { font-size: 26px; letter-spacing: -0.02em; margin: 22px 0 10px; }
    h3 { font-size: 17px; margin: 22px 0 8px; }
    p { color: var(--text-muted); margin: 0 0 14px; }
    ul { color: var(--text-muted); padding-left: 20px; }
    li { margin: 4px 0; }
    .card-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin: 14px 0 18px; }
    .card { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 16px; }
    .card .num { font-size: 28px; font-weight: 800; letter-spacing: -0.03em; color: var(--text); line-height: 1; margin-bottom: 6px; }
    .card .label { font-size: 12px; text-transform: uppercase; letter-spacing: 0.08em; color: var(--text-faint); }
    .card p { font-size: 13px; margin: 8px 0 0; }
    .table-wrap { overflow-x: auto; border: 1px solid var(--border); border-radius: 10px; margin: 14px 0 18px; }
    table { width: 100%; border-collapse: collapse; font-size: 13.5px; }
    th, td { text-align: left; padding: 10px 12px; border-bottom: 1px solid var(--border); vertical-align: top; }
    th { background: var(--surface); color: var(--text); font-weight: 600; font-size: 12px; text-transform: uppercase; letter-spacing: 0.04em; }
    tr:last-child td { border-bottom: 0; }
    td code { white-space: nowrap; }
    .code-block { position: relative; margin: 12px 0 18px; border: 1px solid var(--code-border); border-radius: 10px; background: var(--code-bg); overflow: hidden; }
    .code-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 8px 12px;
      border-bottom: 1px solid var(--code-border);
      background: rgba(255, 255, 255, 0.03);
      color: #9aa0a6;
      font-size: 12px;
      font-family: var(--font-mono);
    }
    .copy-btn {
      border: 1px solid #3d4149;
      background: transparent;
      color: #b5bac1;
      border-radius: 6px;
      padding: 3px 8px;
      font-size: 11px;
      cursor: pointer;
    }
    .copy-btn:hover { color: #fff; border-color: #5865f2; }
    pre { margin: 0; padding: 14px 16px; overflow-x: auto; color: var(--code-text); font-size: 13px; line-height: 1.6; }
    .kv { display: grid; grid-template-columns: 190px 1fr; gap: 8px 16px; margin: 14px 0; }
    .kv dt { color: var(--text); font-weight: 600; font-size: 13px; }
    .kv dd { margin: 0; color: var(--text-muted); font-size: 13px; }
    .pill {
      display: inline-block;
      padding: 1px 7px;
      border-radius: 999px;
      font-size: 11px;
      font-weight: 600;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text-muted);
    }
    .pill.get { color: #57f287; border-color: rgba(87, 242, 135, 0.35); background: rgba(87, 242, 135, 0.08); }
    .pill.post { color: #faa61a; border-color: rgba(250, 166, 26, 0.35); background: rgba(250, 166, 26, 0.08); }
    .os-tabs { display: flex; flex-wrap: wrap; gap: 8px; margin: 14px 0 4px; }
    .os-tab {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 7px 14px;
      border-radius: 999px;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text-muted);
      font: inherit;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
      transition: border-color 0.15s ease, color 0.15s ease, background 0.15s ease;
    }
    .os-tab:hover { border-color: var(--accent); color: var(--text); }
    .os-tab.active { border-color: var(--accent-strong); background: var(--accent-soft); color: var(--text); }
    .os-count {
      display: inline-block;
      min-width: 20px;
      padding: 1px 6px;
      border-radius: 999px;
      background: var(--bg-elevated);
      border: 1px solid var(--border);
      font-size: 11px;
      font-weight: 700;
      color: var(--text-faint);
      text-align: center;
    }
    .os-tab.active .os-count { color: var(--accent); border-color: var(--accent); }
    .links { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
    .link-card {
      display: block;
      padding: 16px;
      border: 1px solid var(--border);
      border-radius: 12px;
      background: var(--surface);
      color: var(--text);
      text-decoration: none;
      transition: border-color 0.15s ease, transform 0.15s ease;
    }
    .link-card:hover { border-color: var(--accent); text-decoration: none; transform: translateY(-1px); }
    .link-card strong { display: block; margin-bottom: 4px; }
    .link-card span { color: var(--text-muted); font-size: 13px; }
    footer {
      margin-top: 48px;
      padding-top: 20px;
      border-top: 1px solid var(--border);
      color: var(--text-faint);
      font-size: 12px;
      display: flex;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
    }
    .mobile-bar { display: none; }
    .backdrop { display: none; }
    @media (max-width: 1080px) {
      .sidebar { transform: translateX(-100%); box-shadow: 12px 0 40px rgba(0, 0, 0, 0.35); }
      .sidebar.open { transform: translateX(0); }
      .main { margin-left: 0; }
      .mobile-bar {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
        padding: 12px 18px;
        border-bottom: 1px solid var(--border);
        background: var(--sidebar-bg);
        position: sticky;
        top: 0;
        z-index: 30;
      }
      .mobile-brand { display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 14px; }
      .mobile-brand .brand-mark { width: 30px; height: 30px; border-radius: 8px; font-size: 11px; }
      .main-inner { padding: 18px 22px 64px; }
      .backdrop.show { display: block; position: fixed; inset: 0; background: rgba(0, 0, 0, 0.5); z-index: 40; }
    }
    @media (max-width: 720px) {
      .card-grid { grid-template-columns: 1fr; }
      .links { grid-template-columns: 1fr; }
      .kv { grid-template-columns: 1fr; }
      .hero h1 { font-size: 34px; }
      .lead { font-size: 16px; }
      .topbar { margin-bottom: 0; }
    }
  </style>
</head>
<body>
  <div class="progress" id="progress"></div>
  <div class="backdrop" id="backdrop"></div>
  <aside class="sidebar" id="sidebar">
    <div class="sidebar-head">
      <div class="brand">
        <div class="brand-mark">DI</div>
        <div>
          <div class="brand-name">discord-identity</div>
          <div class="brand-sub">docs &amp; API</div>
        </div>
      </div>
    </div>
    <div class="search-wrap">
      <input class="search" id="nav-search" type="search" placeholder="Search documentation..." autocomplete="off" aria-label="Search documentation">
    </div>
    <nav class="sidebar-nav" id="sidebar-nav" aria-label="Documentation">
      <div class="nav-section">Getting started</div>
      <a class="nav-link active" href="#overview">Overview</a>
      <a class="nav-link" href="#quickstart">Quick start</a>
      <a class="nav-link" href="#authentication">Authentication</a>
      <div class="nav-section">API reference</div>
      <a class="nav-link" href="#endpoints">Endpoints</a>
      <a class="nav-link" href="#platforms">Platforms &amp; OS</a>
      <a class="nav-link" href="#profiles">Profiles</a>
      <a class="nav-link" href="#identity">Identity response</a>
      <a class="nav-link" href="#custom-ua">Custom UA &amp; XSP</a>
      <a class="nav-link" href="#errors">Errors &amp; CORS</a>
      <div class="nav-section">Guides</div>
      <a class="nav-link" href="#tls">TLS impersonation</a>
      <a class="nav-link" href="#examples">Examples</a>
      <a class="nav-link" href="#links">Links</a>
    </nav>
    <div class="sidebar-footer">
      <div class="status"><span class="dot" id="health-dot"></span><span id="health-text">Checking API status...</span></div>
      <a href="https://github.com/fellio/discord-identity" target="_blank" rel="noreferrer">GitHub repository &nearr;</a>
    </div>
  </aside>

  <div class="mobile-bar">
    <div class="mobile-brand"><div class="brand-mark">DI</div>discord-identity</div>
    <button class="icon-btn" id="menu-toggle" type="button" aria-label="Open navigation">Menu</button>
  </div>

  <main class="main">
    <div class="main-inner">
      <div class="topbar">
        <button class="icon-btn" id="theme-toggle" type="button" aria-label="Toggle color theme"><span id="theme-label">Light</span></button>
      </div>

      <section class="hero" id="overview">
        <div class="eyebrow">Public API &middot; Token-free &middot; No API key</div>
        <h1>Discord client identity,<br><span class="accent">without the guesswork.</span></h1>
        <p class="lead">Generate coherent Discord client identities, X-Super-Properties, and REST/Gateway headers for browser, desktop, Phoenix, and mobile profiles.</p>
        <div class="badges">
          <span class="badge"><strong>No API key</strong></span>
          <span class="badge"><strong>No Discord token</strong></span>
          <span class="badge"><strong>60 profiles</strong></span>
          <span class="badge"><strong>5 platforms</strong></span>
          <span class="badge"><strong>CORS enabled</strong></span>
        </div>
        <div class="actions">
          <a class="btn primary" href="#quickstart">Quick start</a>
          <a class="btn" href="/api/v1/health">Health check</a>
          <a class="btn" href="https://github.com/fellio/discord-identity" target="_blank" rel="noreferrer">GitHub &nearr;</a>
        </div>
        <div class="callout"><strong>Token-free by design.</strong> This API never accepts or returns Discord tokens or cookies. Handoff endpoints stay in the local CLI / Python library.</div>
      </section>

      <section id="quickstart">
        <h2>Quick start</h2>
        <p>No authentication is required. The API base URL is <code>https://mee.bar/api</code>. Legacy <code>/v1/*</code> URLs redirect with <code>308</code> to <code>/api/v1/*</code>.</p>
        <div class="code-block">
          <div class="code-head"><span>bash</span><button class="copy-btn" type="button">Copy</button></div>
          <pre><code># Chrome identity for each OS
curl -s https://mee.bar/api/v1/identity/chrome-windows | jq
curl -s https://mee.bar/api/v1/identity/chrome-macos | jq
curl -s https://mee.bar/api/v1/identity/chrome-linux | jq
curl -s https://mee.bar/api/v1/identity/chrome-android | jq
curl -s https://mee.bar/api/v1/identity/safari-ios | jq

# List all platforms (Windows, macOS, Linux, Android, iOS)
curl -s https://mee.bar/api/v1/platforms | jq

# List profiles for one OS
curl -s 'https://mee.bar/api/v1/profiles?platform=macos' | jq

# Health check
curl -s https://mee.bar/api/v1/health | jq</code></pre>
        </div>
      </section>

      <section id="authentication">
        <h2>Authentication</h2>
        <p>There is <strong>no API key</strong> and <strong>no Discord token</strong> requirement. The API is stateless and returns identity/header/property snapshots only; it does not make Discord requests or validate tokens.</p>
        <ul>
          <li>Query and JSON body fields such as <code>token</code>, <code>authorization</code>, <code>cookie</code>, <code>cookies</code>, <code>access_token</code>, and <code>handoff_token</code> are rejected with <code>400 tokens_not_accepted</code>.</li>
          <li>Responses never include <code>Authorization</code> or <code>Cookie</code>.</li>
          <li>Discord-token-dependent features such as <code>/auth/handoff</code> are intentionally not exposed here.</li>
        </ul>
      </section>

      <section id="endpoints">
        <h2>Endpoints</h2>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Method</th><th>Path</th><th>Description</th></tr></thead>
            <tbody>
              <tr><td><span class="pill get">GET</span></td><td><code>/api</code></td><td>API information and endpoint list</td></tr>
              <tr><td><span class="pill get">GET</span></td><td><code>/api/v1/health</code></td><td>Health check</td></tr>
              <tr><td><span class="pill get">GET</span></td><td><code>/api/v1/platforms</code></td><td>OS summary: profile counts, kinds, families, and example profiles (<code>?platform=</code> also supported)</td></tr>
              <tr><td><span class="pill get">GET</span></td><td><code>/api/v1/platforms/:platform</code></td><td>Profiles for one OS: <code>windows</code>, <code>macos</code>, <code>linux</code>, <code>android</code>, <code>ios</code> (aliases accepted)</td></tr>
              <tr><td><span class="pill get">GET</span></td><td><code>/api/v1/profiles</code></td><td>Profile list with <code>facets</code>; filters: <code>kind</code>, <code>platform</code>, <code>family</code></td></tr>
              <tr><td><span class="pill get">GET</span></td><td><code>/api/v1/profiles/:profile</code></td><td>Profile details (aliases supported)</td></tr>
              <tr><td><span class="pill get">GET</span></td><td><code>/api/v1/tls/:profile</code></td><td>Per-backend TLS impersonation targets (<code>?profile=</code> also supported)</td></tr>
              <tr><td><span class="pill get">GET</span> <span class="pill post">POST</span></td><td><code>/api/v1/properties/:profile</code></td><td>XSP / encoded / headers / gateway headers (also <code>/api/v2/properties/:profile</code>)</td></tr>
              <tr><td><span class="pill get">GET</span> <span class="pill post">POST</span></td><td><code>/api/v1/properties</code></td><td>Select with <code>?profile=</code> or body <code>profile</code></td></tr>
              <tr><td><span class="pill get">GET</span> <span class="pill post">POST</span></td><td><code>/api/v1/identity/:profile</code></td><td>Full identity: REST headers, Gateway headers, IDENTIFY, QoS, time-spent</td></tr>
              <tr><td><span class="pill get">GET</span> <span class="pill post">POST</span></td><td><code>/api/v1/identity</code></td><td>Select with <code>?profile=</code> or body <code>profile</code>; derive from <code>user_agent</code></td></tr>
            </tbody>
          </table>
        </div>
      </section>

      <section id="platforms">
        <h2>Platforms &amp; OS</h2>
        <p>Every major OS is covered: <strong>Windows</strong>, <strong>macOS</strong>, <strong>Linux</strong>, <strong>Android</strong>, and <strong>iOS</strong>. Browse profiles by OS below, or query the API with <code>/api/v1/profiles?platform=&lt;platform&gt;</code> and <code>/api/v1/platforms/:platform</code>. Platform filters accept aliases such as <code>mac</code>, <code>osx</code>, <code>darwin</code>, <code>win</code>, <code>iphone</code>, and <code>ipad</code>.</p>
        <div class="os-tabs" id="os-tabs" role="tablist" aria-label="Operating system">
          <button class="os-tab active" type="button" role="tab" aria-selected="true" data-platform="windows">Windows <span class="os-count">15</span></button>
          <button class="os-tab" type="button" role="tab" aria-selected="false" data-platform="macos">macOS <span class="os-count">16</span></button>
          <button class="os-tab" type="button" role="tab" aria-selected="false" data-platform="linux">Linux <span class="os-count">15</span></button>
          <button class="os-tab" type="button" role="tab" aria-selected="false" data-platform="android">Android <span class="os-count">9</span></button>
          <button class="os-tab" type="button" role="tab" aria-selected="false" data-platform="ios">iOS <span class="os-count">5</span></button>
        </div>
        <p id="os-note">Showing Windows profiles. API: <code>/api/v1/profiles?platform=windows</code></p>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Profile</th><th>Kind</th><th>Family</th><th>Browser / client</th><th>Version</th></tr></thead>
            <tbody id="os-profile-body">
              <tr><td colspan="5">Loading profiles&hellip; You can also query <code>/api/v1/profiles?platform=windows</code> directly.</td></tr>
            </tbody>
          </table>
        </div>
        <div class="code-block">
          <div class="code-head"><span>bash</span><button class="copy-btn" type="button">Copy</button></div>
          <pre><code># Profiles for one OS (aliases accepted)
curl -s https://mee.bar/api/v1/platforms/macos | jq .platform

# Filter profiles by platform, kind, and family
curl -s 'https://mee.bar/api/v1/profiles?platform=linux&amp;kind=desktop' | jq .profiles[].id
curl -s 'https://mee.bar/api/v1/profiles?platform=android&amp;family=chrome' | jq .profiles[].id

# OS-specific identity examples
curl -s https://mee.bar/api/v1/identity/chrome-macos | jq
curl -s https://mee.bar/api/v1/identity/chrome-linux | jq
curl -s https://mee.bar/api/v1/identity/chrome-android | jq
curl -s https://mee.bar/api/v1/identity/safari-ios | jq</code></pre>
        </div>
        <p>Profile counts per OS: Windows 15, macOS 16, Linux 15, Android 9, iOS 5 (60 total). Unknown platform or family filters return <code>400 invalid_filter</code> with an <code>available</code> list.</p>
      </section>

      <section id="profiles">
        <h2>Profiles</h2>
        <div class="card-grid">
          <div class="card"><div class="num">60</div><div class="label">Total profiles</div><p>Browser, Desktop, Phoenix, and mobile app identities across 5 platforms.</p></div>
          <div class="card"><div class="num">30</div><div class="label">Web</div><p>Chrome, Firefox, Safari, Edge, Brave, Opera, Vivaldi, Chromium, Samsung Internet.</p></div>
          <div class="card"><div class="num">24</div><div class="label">Desktop</div><p>Electron and Phoenix across stable, PTB, canary, and development channels on Windows, macOS, and Linux.</p></div>
        </div>
        <p>Mobile app profiles include Discord Android variants, Discord iOS, and iPad. Profile IDs and aliases are accepted anywhere <code>:profile</code> is used.</p>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Alias</th><th>Profile</th><th>Use case</th></tr></thead>
            <tbody>
              <tr><td><code>iphone</code> / <code>ios</code></td><td><code>discord-ios</code></td><td>Discord iOS app</td></tr>
              <tr><td><code>android</code></td><td><code>discord-android</code></td><td>Discord Android app</td></tr>
              <tr><td><code>desktop-stable</code> / <code>standard-windows</code></td><td><code>discord-desktop-stable-windows</code></td><td>Electron stable on Windows</td></tr>
              <tr><td><code>standard-macos</code> / <code>standard-linux</code></td><td><code>discord-desktop-stable-macos</code> / <code>-linux</code></td><td>Electron stable on macOS / Linux</td></tr>
              <tr><td><code>phoenix</code> / <code>phoenix-windows</code></td><td><code>discord-phoenix-stable-windows</code></td><td>Phoenix stable on Windows</td></tr>
              <tr><td><code>phoenix-macos</code> / <code>phoenix-linux</code></td><td><code>discord-phoenix-stable-macos</code> / <code>-linux</code></td><td>Phoenix stable on macOS / Linux</td></tr>
              <tr><td><code>samsung</code></td><td><code>samsung-internet-android</code></td><td>Samsung Internet</td></tr>
            </tbody>
          </table>
        </div>
      </section>

      <section id="identity">
        <h2>Identity response</h2>
        <p>A full identity response contains everything needed to build a coherent session. Reuse the returned identity fields across requests when you need one stable session.</p>
        <dl class="kv">
          <dt><code>profile</code></dt><dd>Resolved profile metadata, including browser version and TLS target.</dd>
          <dt><code>identity</code></dt><dd>Session fields: locale, timezone, app state, launch IDs, heartbeat session ID, fingerprint, installation ID.</dd>
          <dt><code>properties</code> / <code>encoded</code></dt><dd>X-Super-Properties object and its compact base64 encoding.</dd>
          <dt><code>headers</code></dt><dd>REST headers including UA, client hints, X-Super-Properties, and optional fingerprint/installation headers.</dd>
          <dt><code>gateway</code></dt><dd>Gateway URL, upgrade headers, IDENTIFY payload (without token), OP40 QoS heartbeat, and OP41 time-spent payload.</dd>
          <dt><code>metadata</code></dt><dd>Token/cookie flags plus profile source and override metadata.</dd>
        </dl>
        <div class="code-block">
          <div class="code-head"><span>json</span><button class="copy-btn" type="button">Copy</button></div>
          <pre><code>{
  "profile": { "id": "chrome-windows", "kind": "web", "family": "chrome", "platform": "windows" },
  "identity": {
    "locale": "en-US",
    "timezone": "UTC",
    "app_state": "unfocused",
    "client_launch_id": "...",
    "launch_signature": "...",
    "client_heartbeat_session_id": "..."
  },
  "properties": { "...": "X-Super-Properties object" },
  "encoded": "base64-encoded XSP",
  "headers": { "User-Agent": "...", "Sec-CH-UA": "...", "X-Super-Properties": "..." },
  "gateway": {
    "url": "wss://gateway.discord.gg/?v=9&amp;encoding=json&amp;compress=zstd-stream",
    "identify": { "op": 2, "d": { "capabilities": 1767421, "properties": {} } }
  }
}</code></pre>
        </div>
      </section>

      <section id="custom-ua">
        <h2>Custom User-Agent &amp; XSP</h2>
        <p>Pass <code>user_agent</code> to derive a matching profile and recompute the browser version, client hints, and TLS target. Use <code>xsp</code>, <code>super_properties</code>, or <code>xsp_b64</code> to override arbitrary X-Super-Properties fields.</p>
        <div class="code-block">
          <div class="code-head"><span>bash</span><button class="copy-btn" type="button">Copy</button></div>
          <pre><code># Derive a Chrome 142 profile from an arbitrary UA
curl -s -X POST https://mee.bar/api/v1/identity \\
  -H 'content-type: application/json' \\
  -d '{
    "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36",
    "xsp": {"custom_field": "value"}
  }' | jq</code></pre>
        </div>
        <ul>
          <li>Explicit <code>profile</code> plus <code>user_agent</code> must agree on kind, family, and platform.</li>
          <li>Brave, Vivaldi, and Chromium require an explicit profile because their UA alone is ambiguous.</li>
          <li>Dangerous keys (<code>__proto__</code>, <code>prototype</code>, <code>constructor</code>) are rejected.</li>
        </ul>
      </section>

      <section id="errors">
        <h2>Errors &amp; CORS</h2>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Status</th><th>Code</th><th>Meaning</th></tr></thead>
            <tbody>
              <tr><td><code>400</code></td><td><code>invalid_json</code></td><td>Request body is not valid JSON</td></tr>
              <tr><td><code>400</code></td><td><code>invalid_option</code></td><td>Invalid option value or type</td></tr>
              <tr><td><code>400</code></td><td><code>unsupported_option</code></td><td>Unknown query/body field</td></tr>
              <tr><td><code>400</code></td><td><code>tokens_not_accepted</code></td><td>Token or cookie-like field was supplied</td></tr>
              <tr><td><code>400</code></td><td><code>profile_required</code></td><td>No profile or user_agent was provided</td></tr>
              <tr><td><code>404</code></td><td><code>PROFILE_NOT_FOUND</code></td><td>Unknown profile id or alias</td></tr>
              <tr><td><code>405</code></td><td><code>method_not_allowed</code></td><td>Unsupported HTTP method</td></tr>
              <tr><td><code>413</code></td><td><code>body_too_large</code></td><td>Request body exceeds the limit</td></tr>
            </tbody>
          </table>
        </div>
        <p>API responses include <code>Access-Control-Allow-Origin: *</code> and allow <code>GET</code>, <code>POST</code>, and <code>OPTIONS</code>.</p>
      </section>

      <section id="tls">
        <h2>TLS impersonation</h2>
        <p>The Python library and CLI support multiple TLS/HTTP2 impersonation engines. <code>auto</code> prefers <code>impit</code> where it supports the profile and falls back to <code>curl_cffi</code>.</p>
        <p>Every identity, properties, and profile-detail response includes a <code>tls</code> object with per-backend targets. You can also fetch it directly from <code>/api/v1/tls/:profile</code>. Cloudflare Workers cannot change their own outbound TLS ClientHello; use these targets with the local Python client <code>create_tls_session()</code>.</p>
        <div class="code-block">
          <div class="code-head"><span>bash</span><button class="copy-btn" type="button">Copy</button></div>
          <pre><code>curl -s https://mee.bar/api/v1/tls/chrome-windows | jq .tls</code></pre>
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Backend</th><th>Extra</th><th>Notes</th></tr></thead>
            <tbody>
              <tr><td><code>curl_cffi</code></td><td><code>.[tls]</code></td><td>Broadest catalog coverage; default fallback</td></tr>
              <tr><td><code>impit</code></td><td><code>.[tls]</code> / <code>.[impit]</code></td><td>Apify Rust client; preferred by auto where supported</td></tr>
              <tr><td><code>primp</code></td><td><code>.[primp]</code></td><td>Chrome / Edge / Firefox / Safari / Opera + OS overrides</td></tr>
              <tr><td><code>rnet</code></td><td><code>.[rnet]</code></td><td>Rust client with older profile set</td></tr>
              <tr><td><code>wreq</code></td><td><code>.[wreq]</code></td><td>High-fidelity Rust profiles</td></tr>
              <tr><td><code>tls_client</code></td><td><code>.[tls_client]</code></td><td>Go uTLS identifiers</td></tr>
            </tbody>
          </table>
        </div>
        <div class="code-block">
          <div class="code-head"><span>python</span><button class="copy-btn" type="button">Copy</button></div>
          <pre><code>from discord_identity import Identity, get_profile, create_tls_session

identity = Identity(get_profile("chrome-windows"))
session = create_tls_session(identity, backend="auto")
response = session.request(
    "GET",
    "https://discord.com/api/v9/users/@me",
    headers=identity.rest_headers("YOUR_TOKEN"),
)</code></pre>
        </div>
        <div class="callout">No impersonation client can guarantee zero detection. TLS/JA3/JA4 is one signal; keep UA, client hints, XSP, cookies, Gateway IDENTIFY, IP, and request behavior coherent.</div>
      </section>

      <section id="examples">
        <h2>Examples</h2>
        <div class="code-block">
          <div class="code-head"><span>bash</span><button class="copy-btn" type="button">Copy</button></div>
          <pre><code># Identity for Discord Desktop (Electron stable, Windows / macOS / Linux)
curl -s https://mee.bar/api/v1/identity/desktop-stable | jq
curl -s https://mee.bar/api/v1/identity/standard-macos | jq
curl -s https://mee.bar/api/v1/identity/standard-linux | jq

# Properties endpoint (cordapi-style alias)
curl -s https://mee.bar/api/v2/properties/chrome-windows | jq
curl -s https://mee.bar/api/v2/properties/chrome-macos | jq

# Mobile app identities (Android / iOS)
curl -s https://mee.bar/api/v1/identity/android | jq
curl -s https://mee.bar/api/v1/identity/iphone | jq

# Keep one coherent session across requests
curl -s -X POST https://mee.bar/api/v1/identity/chrome-windows \\
  -H 'content-type: application/json' \\
  -d '{
    "locale": "ja",
    "timezone": "Asia/Tokyo",
    "app_state": "focused",
    "launch_id": "00000000-0000-4000-8000-000000000001",
    "launch_signature": "00000000-0000-4000-8000-000000000002",
    "heartbeat_session_id": "00000000-0000-4000-8000-000000000003"
  }' | jq</code></pre>
        </div>
      </section>

      <section id="links">
        <h2>Links</h2>
        <div class="links">
          <a class="link-card" href="https://github.com/fellio/discord-identity" target="_blank" rel="noreferrer"><strong>GitHub repository</strong><span>Source, tests, CLI, and Python library</span></a>
          <a class="link-card" href="https://github.com/fellio/discord-identity/blob/main/README.md" target="_blank" rel="noreferrer"><strong>README</strong><span>Installation, Python API, handoff, and research notes</span></a>
          <a class="link-card" href="https://github.com/fellio/discord-identity/tree/main/worker" target="_blank" rel="noreferrer"><strong>Worker documentation</strong><span>API examples, options, and limitations</span></a>
          <a class="link-card" href="https://github.com/fellio/discord-identity/blob/main/REPORT.md" target="_blank" rel="noreferrer"><strong>Verification report</strong><span>Handoff and public API verification results</span></a>
          <a class="link-card" href="https://github.com/apify/impit" target="_blank" rel="noreferrer"><strong>Apify impit</strong><span>Browser impersonation engine used by the Python transport</span></a>
          <a class="link-card" href="https://github.com/lexiforest/curl_cffi" target="_blank" rel="noreferrer"><strong>curl_cffi</strong><span>libcurl-impersonate bindings and fallback backend</span></a>
        </div>
      </section>

      <footer>
        <span>discord-identity &middot; public token-free API at <code>mee.bar/api</code></span>
        <span>No API key &middot; No Discord token &middot; No cookies</span>
      </footer>
    </div>
  </main>

  <script>
    (function () {
      var root = document.documentElement;
      var themeToggle = document.getElementById('theme-toggle');
      var themeLabel = document.getElementById('theme-label');
      var progress = document.getElementById('progress');
      var sidebar = document.getElementById('sidebar');
      var backdrop = document.getElementById('backdrop');
      var menuToggle = document.getElementById('menu-toggle');
      var search = document.getElementById('nav-search');
      var navLinks = Array.prototype.slice.call(document.querySelectorAll('.nav-link'));

      function syncThemeLabel() {
        if (themeLabel) {
          themeLabel.textContent = root.classList.contains('dark') ? 'Light' : 'Dark';
        }
      }
      syncThemeLabel();
      if (themeToggle) {
        themeToggle.addEventListener('click', function () {
          root.classList.toggle('dark');
          try {
            localStorage.setItem('mee-theme', root.classList.contains('dark') ? 'dark' : 'light');
          } catch (e) {}
          syncThemeLabel();
        });
      }

      function closeSidebar() {
        if (sidebar) sidebar.classList.remove('open');
        if (backdrop) backdrop.classList.remove('show');
      }
      if (menuToggle) {
        menuToggle.addEventListener('click', function () {
          if (sidebar) sidebar.classList.toggle('open');
          if (backdrop) backdrop.classList.toggle('show');
        });
      }
      if (backdrop) backdrop.addEventListener('click', closeSidebar);
      navLinks.forEach(function (link) {
        link.addEventListener('click', closeSidebar);
      });

      if (search) {
        search.addEventListener('input', function () {
          var query = search.value.trim().toLowerCase();
          navLinks.forEach(function (link) {
            var match = !query || link.textContent.toLowerCase().indexOf(query) !== -1;
            link.style.display = match ? '' : 'none';
          });
        });
      }

      function updateProgress() {
        if (!progress) return;
        var max = document.documentElement.scrollHeight - window.innerHeight;
        var ratio = max > 0 ? Math.min(1, Math.max(0, window.scrollY / max)) : 0;
        progress.style.transform = 'scaleX(' + ratio + ')';
      }
      window.addEventListener('scroll', updateProgress, { passive: true });
      updateProgress();

      var sections = Array.prototype.slice.call(document.querySelectorAll('main section[id]'));
      if ('IntersectionObserver' in window) {
        var observer = new IntersectionObserver(function (entries) {
          entries.forEach(function (entry) {
            if (!entry.isIntersecting) return;
            var id = entry.target.getAttribute('id');
            navLinks.forEach(function (link) {
              link.classList.toggle('active', link.getAttribute('href') === '#' + id);
            });
          });
        }, { rootMargin: '-20% 0px -70% 0px', threshold: 0 });
        sections.forEach(function (section) { observer.observe(section); });
      }

      document.querySelectorAll('.copy-btn').forEach(function (button) {
        button.addEventListener('click', function () {
          var block = button.closest('.code-block');
          var code = block ? block.querySelector('pre code') : null;
          if (!code) return;
          var text = code.textContent;
          function done() {
            var old = button.textContent;
            button.textContent = 'Copied';
            setTimeout(function () { button.textContent = old; }, 1200);
          }
          if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(text).then(done).catch(function () {});
          } else {
            var area = document.createElement('textarea');
            area.value = text;
            document.body.appendChild(area);
            area.select();
            try { document.execCommand('copy'); done(); } catch (e) {}
            document.body.removeChild(area);
          }
        });
      });

      var healthDot = document.getElementById('health-dot');
      var healthText = document.getElementById('health-text');
      if (healthDot && healthText) {
        fetch('/api/v1/health')
          .then(function (response) { return response.ok ? response.json() : Promise.reject(); })
          .then(function (data) {
            healthDot.classList.add('ok');
            healthText.textContent = 'API online' + (data.version ? ' · v' + data.version : '');
          })
          .catch(function () {
            healthDot.classList.add('err');
            healthText.textContent = 'API unreachable';
          });
      }

      var osTabs = Array.prototype.slice.call(document.querySelectorAll('.os-tab'));
      var osBody = document.getElementById('os-profile-body');
      var osNote = document.getElementById('os-note');
      var platformLabels = { windows: 'Windows', macos: 'macOS', linux: 'Linux', android: 'Android', ios: 'iOS' };
      var platformData = {};
      var activePlatform = 'windows';

      function escapeHtml(value) {
        return String(value == null ? '' : value)
          .replace(/&/g, '&amp;')
          .replace(/</g, '&lt;')
          .replace(/>/g, '&gt;')
          .replace(/"/g, '&quot;');
      }

      function renderPlatform(platform) {
        activePlatform = platform;
        osTabs.forEach(function (tab) {
          var selected = tab.getAttribute('data-platform') === platform;
          tab.classList.toggle('active', selected);
          tab.setAttribute('aria-selected', selected ? 'true' : 'false');
        });
        if (!osBody) return;
        var entry = platformData[platform];
        if (!entry || !entry.profiles.length) {
          osBody.innerHTML = '<tr><td colspan="5">Profiles are loaded from <code>/api/v1/profiles</code>. Query <code>/api/v1/profiles?platform=' + escapeHtml(platform) + '</code> directly.</td></tr>';
          if (osNote) osNote.textContent = 'API: /api/v1/profiles?platform=' + platform;
          return;
        }
        osBody.innerHTML = entry.profiles.map(function (profile) {
          var version = profile.client_version || profile.browser_version || '';
          var client = profile.browser || profile.family;
          return '<tr>' +
            '<td><a href="/api/v1/identity/' + encodeURIComponent(profile.id) + '" target="_blank" rel="noreferrer"><code>' + escapeHtml(profile.id) + '</code></a></td>' +
            '<td>' + escapeHtml(profile.kind) + '</td>' +
            '<td>' + escapeHtml(profile.family) + '</td>' +
            '<td>' + escapeHtml(client) + '</td>' +
            '<td>' + escapeHtml(version) + '</td>' +
            '</tr>';
        }).join('');
        if (osNote) {
          osNote.textContent = 'Showing ' + entry.profiles.length + ' of ' + entry.total + ' profiles for ' + (platformLabels[platform] || platform) + '. API: /api/v1/profiles?platform=' + platform;
        }
      }

      osTabs.forEach(function (tab) {
        tab.addEventListener('click', function () {
          renderPlatform(tab.getAttribute('data-platform'));
        });
      });

      if (osTabs.length && osBody) {
        fetch('/api/v1/profiles')
          .then(function (response) { return response.ok ? response.json() : Promise.reject(); })
          .then(function (data) {
            var profiles = data.profiles || [];
            var grouped = {};
            profiles.forEach(function (profile) {
              if (!grouped[profile.platform]) {
                grouped[profile.platform] = { profiles: [], total: profiles.length };
              }
              grouped[profile.platform].profiles.push(profile);
            });
            platformData = grouped;
            renderPlatform(activePlatform);
          })
          .catch(function () {
            osBody.innerHTML = '<tr><td colspan="5">Could not load profiles from <code>/api/v1/profiles</code>. Try again or query the API directly.</td></tr>';
          });
      }
    })();
  </script>
</body>
</html>`;
