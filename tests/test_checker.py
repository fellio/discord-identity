from __future__ import annotations

import contextlib
import io
import json
import unittest
import urllib.error
from typing import Any
from unittest.mock import patch

from discord_identity import (
    DEFAULT_CHECKER_USER_AGENT,
    Identity,
    TokenCheckResult,
    check_token,
    checker_headers,
    get_profile,
    list_profiles,
)
from discord_identity import cli


class FakeHTTPResponse:
    def __init__(
        self,
        status: int,
        body: Any,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.status = status
        self.code = status
        self._body = (
            body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        )
        self.headers = headers or {}

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "FakeHTTPResponse":
        return self

    def __exit__(self, *args: Any) -> bool:
        return False


def http_error(
    status: int,
    body: Any,
    headers: dict[str, str] | None = None,
) -> urllib.error.HTTPError:
    raw = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
    return urllib.error.HTTPError(
        "https://discord.com/api/v9/users/@me",
        status,
        "error",
        headers or {},
        io.BytesIO(raw),
    )


class CheckerHeaderTests(unittest.TestCase):
    def test_checker_headers_are_minimal(self):
        headers = checker_headers("AUTH_SECRET")
        self.assertEqual(headers["Authorization"], "AUTH_SECRET")
        self.assertEqual(headers["Accept"], "*/*")
        self.assertEqual(headers["Accept-Language"], "en-US,en;q=0.9")
        self.assertEqual(headers["User-Agent"], DEFAULT_CHECKER_USER_AGENT)
        self.assertEqual(headers["X-Discord-Locale"], "en-US")
        self.assertEqual(headers["X-Debug-Options"], "bugReporterEnabled")
        self.assertEqual(headers["Content-Type"], "application/json")
        lowered = {key.lower() for key in headers}
        forbidden = {
            "x-super-properties",
            "cookie",
            "x-fingerprint",
            "x-installation-id",
            "sec-ch-ua",
            "sec-ch-ua-mobile",
            "sec-ch-ua-platform",
            "origin",
            "referer",
            "sec-fetch-dest",
            "sec-fetch-mode",
            "sec-fetch-site",
            "x-discord-timezone",
        }
        self.assertFalse(lowered & forbidden, lowered & forbidden)

    def test_checker_headers_locale(self):
        headers = checker_headers("AUTH_SECRET", locale="ja")
        self.assertEqual(headers["Accept-Language"], "ja,en-US;q=0.9,en;q=0.8")
        self.assertEqual(headers["X-Discord-Locale"], "ja")

    def test_checker_headers_require_token(self):
        with self.assertRaises(ValueError):
            checker_headers("")


class CheckTokenTests(unittest.TestCase):
    def test_check_token_success(self):
        captured: dict[str, Any] = {}

        def fake_urlopen(request, timeout=None):
            captured["request"] = request
            captured["timeout"] = timeout
            return FakeHTTPResponse(200, {"id": "123", "username": "tester"})

        result = check_token("AUTH_SECRET", urlopen=fake_urlopen, timeout=7.5)
        self.assertTrue(result.ok)
        self.assertEqual(result.status, 200)
        self.assertEqual(result.user["id"], "123")
        self.assertEqual(result.user["username"], "tester")
        self.assertNotIn("AUTH_SECRET", json.dumps(result.as_dict()))
        self.assertEqual(captured["timeout"], 7.5)
        request = captured["request"]
        header_names = {key.lower() for key in request.headers}
        self.assertNotIn("x-super-properties", header_names)
        self.assertNotIn("cookie", header_names)
        self.assertEqual(request.get_header("Authorization"), "AUTH_SECRET")

    def test_check_token_401(self):
        def fake_urlopen(request, timeout=None):
            raise http_error(401, {"message": "401: Unauthorized", "code": 0})

        result = check_token("AUTH_SECRET", urlopen=fake_urlopen)
        self.assertFalse(result.ok)
        self.assertEqual(result.status, 401)
        self.assertEqual(result.error, "401: Unauthorized")
        self.assertEqual(result.code, 0)
        self.assertEqual(result.user, {})
        self.assertNotIn("AUTH_SECRET", json.dumps(result.as_dict()))

    def test_check_token_429_retry_after(self):
        def fake_urlopen(request, timeout=None):
            raise http_error(
                429,
                {
                    "message": "You are being rate limited.",
                    "retry_after": 1.5,
                    "global": False,
                },
            )

        result = check_token("AUTH_SECRET", urlopen=fake_urlopen)
        self.assertFalse(result.ok)
        self.assertEqual(result.status, 429)
        self.assertEqual(result.retry_after, 1.5)
        self.assertEqual(result.error, "You are being rate limited.")

    def test_check_token_network_error(self):
        def fake_urlopen(request, timeout=None):
            raise urllib.error.URLError("boom")

        result = check_token("AUTH_SECRET", urlopen=fake_urlopen)
        self.assertFalse(result.ok)
        self.assertEqual(result.status, 0)
        self.assertIn("request failed", result.error)

    def test_check_token_does_not_retry(self):
        calls = []

        def fake_urlopen(request, timeout=None):
            calls.append(request)
            raise http_error(401, {"message": "401: Unauthorized", "code": 0})

        check_token("AUTH_SECRET", urlopen=fake_urlopen)
        self.assertEqual(len(calls), 1)


class CheckerCliTests(unittest.TestCase):
    def test_cli_check_requires_confirm_live(self):
        err = io.StringIO()
        with patch(
            "discord_identity.cli.check_token",
            side_effect=AssertionError("must not call network"),
        ):
            with contextlib.redirect_stderr(err):
                code = cli.main(["check", "--token", "AUTH_SECRET"])
        self.assertEqual(code, 2)
        self.assertIn("--confirm-live", err.getvalue())
        self.assertNotIn("AUTH_SECRET", err.getvalue())

    def test_cli_check_json_redacts_token(self):
        out = io.StringIO()
        result = TokenCheckResult(
            status=200, ok=True, user={"id": "1", "username": "tester"}
        )
        with patch("discord_identity.cli.check_token", return_value=result):
            with contextlib.redirect_stdout(out):
                code = cli.main(
                    [
                        "check",
                        "--token",
                        "AUTH_SECRET",
                        "--confirm-live",
                        "--json",
                    ]
                )
        self.assertEqual(code, 0)
        data = json.loads(out.getvalue())
        self.assertEqual(data["status"], 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["user"]["username"], "tester")
        self.assertNotIn("AUTH_SECRET", out.getvalue())

    def test_cli_check_text_output(self):
        out = io.StringIO()
        result = TokenCheckResult(
            status=200, ok=True, user={"id": "1", "username": "tester"}
        )
        with patch("discord_identity.cli.check_token", return_value=result):
            with contextlib.redirect_stdout(out):
                code = cli.main(
                    ["check", "--token", "AUTH_SECRET", "--confirm-live"]
                )
        self.assertEqual(code, 0)
        self.assertIn("status: 200 (ok)", out.getvalue())
        self.assertIn("tester (1)", out.getvalue())
        self.assertNotIn("AUTH_SECRET", out.getvalue())

    def test_cli_check_failure_exit_code(self):
        out = io.StringIO()
        result = TokenCheckResult(
            status=401, ok=False, error="401: Unauthorized", code=0
        )
        with patch("discord_identity.cli.check_token", return_value=result):
            with contextlib.redirect_stdout(out):
                code = cli.main(
                    ["check", "--token", "AUTH_SECRET", "--confirm-live"]
                )
        self.assertEqual(code, 1)
        self.assertIn("status: 401 (failed)", out.getvalue())
        self.assertIn("401: Unauthorized", out.getvalue())
        self.assertNotIn("AUTH_SECRET", out.getvalue())


class ProfileBrowserFieldTests(unittest.TestCase):
    def test_all_profiles_have_non_empty_xsp_browser(self):
        for profile in list_profiles():
            browser = Identity(profile).super_properties().get("browser")
            self.assertIsInstance(browser, str, profile.id)
            self.assertTrue(browser, profile.id)

    def test_key_profile_browser_values(self):
        expected = {
            "chrome-macos": "Chrome",
            "firefox-windows": "Firefox",
            "edge-windows": "Edge",
            "safari-macos": "Safari",
            "brave-windows": "Chrome",
            "discord-desktop-stable-windows": "Discord Client",
            "discord-phoenix-stable-windows": "Discord Client",
            "discord-android": "Discord Android",
            "discord-ios": "Discord iOS",
        }
        for profile_id, browser in expected.items():
            profile = get_profile(profile_id)
            self.assertEqual(
                Identity(profile).super_properties().get("browser"),
                browser,
                profile_id,
            )


if __name__ == "__main__":
    unittest.main()
