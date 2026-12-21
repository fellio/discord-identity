from __future__ import annotations

import unittest
from unittest.mock import patch

from discord_identity import Identity, get_profile
from discord_identity.transport import (
    CookieStore,
    ResponseHeaders,
    TLSResponse,
    TLSSession,
    normalize_tls_backend,
    resolve_tls_backend,
    tls_target_for_backend,
)

CHROME_142_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
)


def chrome142():
    return get_profile(
        "chrome-windows",
        user_agent=CHROME_142_UA,
        browser_version="142.0.0.0",
        browser_major=142,
    )


class TransportMappingTests(unittest.TestCase):
    def target(self, profile, backend, strict=False):
        return tls_target_for_backend(profile, backend, strict=strict)

    def test_impit_targets(self):
        self.assertEqual(self.target(chrome142(), "impit").target, "chrome142")
        self.assertEqual(
            self.target(get_profile("discord-desktop-stable-windows"), "impit").target,
            "chrome151",
        )
        self.assertEqual(
            self.target(get_profile("firefox-windows"), "impit").target,
            "firefox158",
        )
        self.assertEqual(
            self.target(get_profile("edge-windows"), "impit").target,
            "chrome155",
        )
        self.assertEqual(
            self.target(get_profile("safari-ios"), "impit").target,
            "ios18",
        )
        self.assertIsNone(self.target(get_profile("safari-macos"), "impit"))
        self.assertIsNone(
            self.target(get_profile("discord-android"), "impit", strict=True)
        )
        self.assertEqual(
            self.target(get_profile("discord-android"), "impit").target,
            "chrome131",
        )
        self.assertIsNone(
            self.target(get_profile("discord-ios"), "impit", strict=True)
        )
        self.assertEqual(
            self.target(get_profile("discord-ios"), "impit").target,
            "ios18",
        )

    def test_primp_targets(self):
        target = self.target(chrome142(), "primp")
        self.assertEqual(target.target, "chrome_144")
        self.assertEqual(target.options, {"impersonate_os": "windows"})

        edge = self.target(get_profile("edge-windows"), "primp")
        self.assertEqual(edge.target, "edge_154")
        self.assertEqual(edge.options, {"impersonate_os": "windows"})

        firefox = self.target(get_profile("firefox-windows"), "primp")
        self.assertEqual(firefox.target, "firefox_153")

        safari = self.target(get_profile("safari-macos"), "primp")
        self.assertEqual(safari.target, "safari_26.4")
        self.assertEqual(safari.options, {"impersonate_os": "macos"})

        safari_ios = self.target(get_profile("safari-ios"), "primp")
        self.assertEqual(safari_ios.target, "safari_26.4")
        self.assertEqual(safari_ios.options, {"impersonate_os": "ios"})

        android = self.target(get_profile("discord-android"), "primp")
        self.assertEqual(android.target, "chrome_144")
        self.assertEqual(android.options, {"impersonate_os": "android"})

    def test_wreq_targets(self):
        self.assertEqual(self.target(chrome142(), "wreq").target, "Chrome142")
        self.assertEqual(
            self.target(get_profile("edge-windows"), "wreq").target,
            "Edge148",
        )
        self.assertEqual(
            self.target(get_profile("firefox-windows"), "wreq").target,
            "Firefox152",
        )
        self.assertEqual(
            self.target(get_profile("safari-macos"), "wreq").target,
            "Safari26_4",
        )
        self.assertEqual(
            self.target(get_profile("safari-ios"), "wreq").target,
            "SafariIos26_2",
        )
        self.assertEqual(
            self.target(get_profile("discord-android"), "wreq").target,
            "OkHttp5",
        )

    def test_rnet_targets(self):
        self.assertEqual(self.target(chrome142(), "rnet").target, "Chrome137")
        self.assertEqual(
            self.target(get_profile("edge-windows"), "rnet").target,
            "Edge134",
        )
        self.assertEqual(
            self.target(get_profile("firefox-windows"), "rnet").target,
            "Firefox139",
        )
        self.assertEqual(
            self.target(get_profile("safari-macos"), "rnet").target,
            "Safari18_5",
        )
        self.assertEqual(
            self.target(get_profile("safari-ios"), "rnet").target,
            "SafariIos18_1_1",
        )
        self.assertEqual(
            self.target(get_profile("discord-android"), "rnet").target,
            "OkHttp5",
        )

    def test_tls_client_targets(self):
        self.assertEqual(
            self.target(chrome142(), "tls_client").target,
            "chrome_144",
        )
        self.assertEqual(
            self.target(get_profile("brave-windows"), "tls_client").target,
            "brave_146",
        )
        self.assertEqual(
            self.target(get_profile("edge-windows"), "tls_client").target,
            "chrome_152",
        )
        self.assertEqual(
            self.target(get_profile("firefox-windows"), "tls_client").target,
            "firefox_148",
        )
        self.assertEqual(
            self.target(get_profile("safari-macos"), "tls_client").target,
            "safari_16_0",
        )
        self.assertEqual(
            self.target(get_profile("safari-ios"), "tls_client").target,
            "safari_ios_26_0",
        )
        self.assertEqual(
            self.target(get_profile("discord-android"), "tls_client").target,
            "okhttp4_android_13",
        )

    def test_curl_cffi_target_uses_profile_value(self):
        self.assertEqual(self.target(chrome142(), "curl_cffi").target, "chrome142")
        self.assertEqual(
            self.target(get_profile("safari-macos"), "curl_cffi").target,
            "safari270",
        )


class BackendSelectionTests(unittest.TestCase):
    def test_normalize_aliases(self):
        self.assertEqual(normalize_tls_backend("curl"), "curl_cffi")
        self.assertEqual(normalize_tls_backend("tls-client"), "tls_client")
        self.assertEqual(normalize_tls_backend("AUTO"), "auto")
        with self.assertRaises(ValueError):
            normalize_tls_backend("unknown")

    def test_auto_prefers_impit_then_curl_cffi(self):
        identity = Identity(chrome142())
        with patch(
            "discord_identity.transport._backend_available",
            side_effect=lambda name: name in ("impit", "curl_cffi"),
        ):
            self.assertEqual(resolve_tls_backend(identity, "auto"), "impit")
        safari = Identity(get_profile("safari-macos"))
        with patch(
            "discord_identity.transport._backend_available",
            side_effect=lambda name: name in ("impit", "curl_cffi"),
        ):
            self.assertEqual(resolve_tls_backend(safari, "auto"), "curl_cffi")
        android = Identity(get_profile("discord-android"))
        with patch(
            "discord_identity.transport._backend_available",
            side_effect=lambda name: name in ("impit", "curl_cffi"),
        ):
            self.assertEqual(resolve_tls_backend(android, "auto"), "curl_cffi")

    def test_auto_falls_back_to_other_installed_backends(self):
        identity = Identity(chrome142())
        with patch(
            "discord_identity.transport._backend_available",
            side_effect=lambda name: name == "wreq",
        ):
            self.assertEqual(resolve_tls_backend(identity, "auto"), "wreq")

    def test_auto_without_backends_raises(self):
        identity = Identity(chrome142())
        with patch("discord_identity.transport._backend_available", return_value=False):
            with self.assertRaises(RuntimeError):
                resolve_tls_backend(identity, "auto")

    def test_explicit_unavailable_backend_raises_with_hint(self):
        identity = Identity(chrome142())
        with patch("discord_identity.transport._backend_available", return_value=False):
            with self.assertRaises(RuntimeError) as ctx:
                resolve_tls_backend(identity, "impit")
        self.assertIn("pip install", str(ctx.exception))


class ResponseAndSessionTests(unittest.TestCase):
    def test_response_headers_preserve_multiple_values(self):
        headers = ResponseHeaders(
            [
                (b"Set-Cookie", b"a=1; Path=/"),
                (b"set-cookie", b"b=2; Path=/"),
                (b"Content-Type", b"application/json"),
            ]
        )
        self.assertEqual(headers.get_list("set-cookie"), ["a=1; Path=/", "b=2; Path=/"])
        self.assertEqual(headers.get("content-type"), "application/json")
        self.assertEqual(dict(headers)["set-cookie"], "a=1; Path=/")

    def test_cookie_store(self):
        store = CookieStore()
        store.update_from_headers(
            ResponseHeaders(
                [
                    ("Set-Cookie", "__dcfduid=one; Path=/; HttpOnly"),
                    ("Set-Cookie", "__sdcfduid=two; Path=/"),
                ]
            )
        )
        store.update({"extra": "value"})
        self.assertEqual(
            store.get_dict(),
            {"__dcfduid": "one", "__sdcfduid": "two", "extra": "value"},
        )

    def test_tls_session_normalizes_request_and_cookies(self):
        class FakeAdapter:
            def __init__(self):
                self.calls = []
                self.closed = False

            def request(self, method, url, *, headers=None, body=None, timeout=None):
                self.calls.append((method, url, headers, body, timeout))
                return TLSResponse(
                    200,
                    ResponseHeaders(
                        [
                            ("Content-Type", "application/json"),
                            ("Set-Cookie", "foo=bar; Path=/"),
                        ]
                    ),
                    b'{"ok":true}',
                    url,
                    {"server": "cookie"},
                )

            def close(self):
                self.closed = True

        adapter = FakeAdapter()
        session = TLSSession(Identity(chrome142()), "fake", adapter)
        response = session.request(
            "POST",
            "https://example.test/path",
            headers={"X-Test": "1"},
            json={"a": 1},
            timeout=5,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"ok": True})
        self.assertEqual(response.text, '{"ok":true}')
        self.assertEqual(
            adapter.calls[0],
            (
                "POST",
                "https://example.test/path",
                {"X-Test": "1"},
                b'{"a":1}',
                5,
            ),
        )
        self.assertEqual(
            session.cookies.get_dict(),
            {"foo": "bar", "server": "cookie"},
        )
        session.close()
        self.assertTrue(adapter.closed)
