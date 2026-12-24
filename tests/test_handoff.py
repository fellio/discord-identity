from __future__ import annotations

import contextlib
import io
import json
import unittest
from dataclasses import dataclass, field
from typing import Any
from unittest.mock import patch

from discord_identity import Identity, get_profile
from discord_identity import cli
from discord_identity.handoff import (
    HandoffError,
    HandoffResult,
    HandoffToken,
    create_handoff_token,
    exchange_handoff_token,
    handoff_identity,
)


@dataclass
class FakeResponse:
    status_code: int
    body: Any
    headers: dict[str, Any] = field(default_factory=dict)

    @property
    def content(self) -> bytes:
        if isinstance(self.body, bytes):
            return self.body
        if isinstance(self.body, str):
            return self.body.encode("utf-8")
        return json.dumps(self.body).encode("utf-8")


class FakeSession:
    def __init__(self, responses: list[Any]) -> None:
        self.responses = list(responses)
        self.calls: list[dict[str, Any]] = []
        self.closed = False

    def close(self) -> None:
        self.closed = True

    def request(
        self,
        method: str,
        url: str,
        headers: dict[str, str] | None = None,
        data: bytes | None = None,
        timeout: float | None = None,
    ) -> Any:
        self.calls.append(
            {
                "method": method,
                "url": url,
                "headers": dict(headers or {}),
                "data": data,
                "timeout": timeout,
            }
        )
        if not self.responses:
            raise AssertionError("no fake response left")
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class HandoffTests(unittest.TestCase):
    def test_create_handoff_uses_selected_tls_backend(self):
        identity = Identity(get_profile("chrome-windows"))
        session = FakeSession(
            [FakeResponse(200, {"handoff_token": "HANDOFF_SECRET"})]
        )
        with patch(
            "discord_identity.handoff.create_tls_session", return_value=session
        ) as factory:
            token = create_handoff_token(
                identity,
                "AUTH_SECRET",
                backend="impit",
                sleep=lambda _: None,
            )
        factory.assert_called_once_with(identity, backend="impit")
        self.assertEqual(token.handoff_token, "HANDOFF_SECRET")
        self.assertTrue(session.closed)

    def test_create_handoff_uses_source_identity_and_authorization(self):
        identity = Identity(
            get_profile("chrome-windows"),
            cookies="__dcfduid=old; foo=bar",
            fingerprint="fp-1",
        )
        session = FakeSession(
            [
                FakeResponse(
                    200,
                    {"handoff_token": "HANDOFF_SECRET"},
                    headers={
                        "Set-Cookie": [
                            "__dcfduid=new; Path=/; HttpOnly",
                            "__sdcfduid=snew; Path=/",
                        ]
                    },
                )
            ]
        )
        token = create_handoff_token(
            identity,
            "AUTH_SECRET",
            key="key-1",
            session=session,
            sleep=lambda _: None,
        )
        self.assertEqual(token.key, "key-1")
        self.assertEqual(token.handoff_token, "HANDOFF_SECRET")
        self.assertNotIn("HANDOFF_SECRET", repr(token))
        self.assertEqual(token.as_dict()["handoff_token"], "<REDACTED>")
        self.assertEqual(token.as_dict(show_token=True)["handoff_token"], "HANDOFF_SECRET")

        call = session.calls[0]
        self.assertEqual(call["method"], "POST")
        self.assertEqual(call["url"], "https://discord.com/api/v9/auth/handoff")
        self.assertEqual(call["headers"]["Authorization"], "AUTH_SECRET")
        self.assertEqual(call["headers"]["Content-Type"], "application/json")
        self.assertEqual(call["headers"]["User-Agent"], identity.profile.user_agent)
        self.assertEqual(call["headers"]["X-Fingerprint"], "fp-1")
        self.assertIn("foo=bar", call["headers"]["Cookie"])
        self.assertEqual(call["data"], b'{"key":"key-1"}')
        self.assertIn("__dcfduid=new", identity.cookies)
        self.assertIn("__sdcfduid=snew", identity.cookies)
        self.assertIn("foo=bar", identity.cookies)

    def test_create_handoff_minimal_headers_omits_xsp_and_identity_headers(self):
        identity = Identity(
            get_profile("chrome-windows"),
            cookies="foo=bar",
            fingerprint="fp-1",
        )
        session = FakeSession(
            [FakeResponse(200, {"handoff_token": "HANDOFF_SECRET"})]
        )
        token = create_handoff_token(
            identity,
            "AUTH_SECRET",
            key="key-1",
            session=session,
            sleep=lambda _: None,
            minimal_headers=True,
        )
        self.assertEqual(token.key, "key-1")
        self.assertEqual(token.handoff_token, "HANDOFF_SECRET")
        call = session.calls[0]
        headers = call["headers"]
        self.assertEqual(headers["Authorization"], "AUTH_SECRET")
        self.assertEqual(headers["Content-Type"], "application/json")
        self.assertIn("User-Agent", headers)
        self.assertIn("Accept", headers)
        self.assertIn("Accept-Language", headers)
        self.assertIn("X-Discord-Locale", headers)
        self.assertIn("X-Debug-Options", headers)
        self.assertNotIn("X-Super-Properties", headers)
        self.assertNotIn("Cookie", headers)
        self.assertNotIn("X-Fingerprint", headers)
        self.assertNotIn("Sec-CH-UA", headers)
        self.assertNotIn("Origin", headers)
        self.assertNotIn("Referer", headers)
        self.assertNotIn("Sec-Fetch-Site", headers)
        self.assertEqual(call["data"], b'{"key":"key-1"}')

    def test_exchange_omits_authorization_and_merges_cookies(self):
        identity = Identity(
            get_profile("discord-desktop-stable-windows"),
            cookies="foo=bar",
            fingerprint="fp-target",
        )
        session = FakeSession(
            [
                FakeResponse(
                    200,
                    {"token": "NEW_TOKEN", "user": {"id": "123456789012345678"}},
                    headers={
                        "Set-Cookie": [
                            "__dcfduid=newdcf; Path=/; HttpOnly",
                            "__sdcfduid=newsdcf; Path=/",
                        ]
                    },
                )
            ]
        )
        result = exchange_handoff_token(
            identity,
            key="key-1",
            handoff_token="HANDOFF_SECRET",
            session=session,
            sleep=lambda _: None,
        )
        self.assertEqual(result.token, "NEW_TOKEN")
        self.assertEqual(result.user["id"], "123456789012345678")
        self.assertEqual(
            result.cookies, "__dcfduid=newdcf; __sdcfduid=newsdcf"
        )
        self.assertNotIn("NEW_TOKEN", repr(result))
        self.assertNotIn("newdcf", repr(result))
        self.assertEqual(result.as_dict()["token"], "<REDACTED>")
        self.assertEqual(result.as_dict(show_token=True)["token"], "NEW_TOKEN")
        self.assertIn("__dcfduid=newdcf", identity.cookies)
        self.assertIn("__sdcfduid=newsdcf", identity.cookies)
        self.assertIn("foo=bar", identity.cookies)

        call = session.calls[0]
        self.assertEqual(call["url"], "https://discord.com/api/v9/auth/handoff/exchange")
        self.assertNotIn("Authorization", call["headers"])
        self.assertEqual(call["headers"]["Content-Type"], "application/json")
        self.assertEqual(call["headers"]["User-Agent"], identity.profile.user_agent)
        self.assertEqual(call["headers"]["X-Fingerprint"], "fp-target")
        self.assertEqual(
            json.loads(call["data"].decode()),
            {"key": "key-1", "handoff_token": "HANDOFF_SECRET"},
        )

    def test_handoff_identity_uses_source_for_create_and_target_for_exchange(self):
        source = Identity(get_profile("chrome-windows"))
        target = Identity(get_profile("discord-desktop-stable-windows"))
        source_session = FakeSession(
            [FakeResponse(200, {"handoff_token": "HANDOFF_SECRET"})]
        )
        target_session = FakeSession(
            [
                FakeResponse(
                    200,
                    {"token": "NEW_TOKEN", "user": {"id": "42"}},
                )
            ]
        )
        result = handoff_identity(
            source,
            target,
            "AUTH_SECRET",
            key="key-42",
            source_session=source_session,
            target_session=target_session,
            sleep=lambda _: None,
        )
        self.assertEqual(result.token, "NEW_TOKEN")
        create_call = source_session.calls[0]
        exchange_call = target_session.calls[0]
        self.assertEqual(create_call["headers"]["User-Agent"], source.profile.user_agent)
        self.assertEqual(create_call["headers"]["Authorization"], "AUTH_SECRET")
        self.assertEqual(exchange_call["headers"]["User-Agent"], target.profile.user_agent)
        self.assertNotIn("Authorization", exchange_call["headers"])
        self.assertEqual(
            json.loads(exchange_call["data"].decode()),
            {"key": "key-42", "handoff_token": "HANDOFF_SECRET"},
        )

    def test_exchange_error_and_cookie_capture(self):
        identity = Identity(get_profile("chrome-windows"))
        body = {
            "message": "Invalid Form Body",
            "code": 50035,
            "errors": {
                "handoff_token": {
                    "_errors": [{"code": "TOKEN_INVALID", "message": "Invalid token"}]
                }
            },
        }
        session = FakeSession(
            [
                FakeResponse(
                    400,
                    body,
                    headers={"Set-Cookie": "__dcfduid=err; Path=/"},
                )
            ]
        )
        with self.assertRaises(HandoffError) as ctx:
            exchange_handoff_token(
                identity,
                key="key-1",
                handoff_token="bad",
                session=session,
                sleep=lambda _: None,
            )
        error = ctx.exception
        self.assertEqual(error.status, 400)
        self.assertEqual(error.code, 50035)
        self.assertEqual(error.message, "Invalid Form Body")
        self.assertEqual(error.errors["handoff_token"]["_errors"][0]["code"], "TOKEN_INVALID")
        self.assertIn("HTTP 400", str(error))
        self.assertIn("__dcfduid=err", identity.cookies)

    def test_retry_after_on_429(self):
        identity = Identity(get_profile("chrome-windows"))
        session = FakeSession(
            [
                FakeResponse(429, {"message": "You are being rate limited.", "retry_after": 1.5}),
                FakeResponse(200, {"handoff_token": "HANDOFF_SECRET"}),
            ]
        )
        sleeps: list[float] = []
        token = create_handoff_token(
            identity,
            "AUTH_SECRET",
            key="key-1",
            session=session,
            sleep=sleeps.append,
        )
        self.assertEqual(token.handoff_token, "HANDOFF_SECRET")
        self.assertEqual(len(session.calls), 2)
        self.assertEqual(sleeps, [1.5])

    def test_required_arguments_and_missing_response_fields(self):
        identity = Identity(get_profile("chrome-windows"))
        with self.assertRaises(ValueError):
            create_handoff_token(identity, "")
        with self.assertRaises(ValueError):
            exchange_handoff_token(identity, key="", handoff_token="x")
        with self.assertRaises(ValueError):
            exchange_handoff_token(identity, key="k", handoff_token="")

        session = FakeSession([FakeResponse(200, {})])
        with self.assertRaises(HandoffError) as ctx:
            create_handoff_token(
                identity,
                "AUTH_SECRET",
                session=session,
                sleep=lambda _: None,
            )
        self.assertIn("handoff_token missing", str(ctx.exception))

        session = FakeSession([FakeResponse(200, {"user": {"id": "1"}})])
        with self.assertRaises(HandoffError) as ctx:
            exchange_handoff_token(
                identity,
                key="k",
                handoff_token="h",
                session=session,
                sleep=lambda _: None,
            )
        self.assertIn("token missing", str(ctx.exception))


class HandoffCliTests(unittest.TestCase):
    def test_cli_handoff_create_redacts_tokens(self):
        out = io.StringIO()
        with patch(
            "discord_identity.cli.create_handoff_token",
            return_value=HandoffToken(key="key-1", handoff_token="HANDOFF_SECRET"),
        ) as mocked:
            with contextlib.redirect_stdout(out):
                code = cli.main(
                    [
                        "handoff",
                        "create",
                        "chrome-windows",
                        "--token",
                        "AUTH_SECRET",
                        "--key",
                        "key-1",
                        "--confirm-live",
                    ]
                )
        self.assertEqual(code, 0)
        self.assertNotIn("AUTH_SECRET", out.getvalue())
        self.assertNotIn("HANDOFF_SECRET", out.getvalue())
        self.assertIn("<REDACTED>", out.getvalue())
        data = json.loads(out.getvalue())
        self.assertEqual(data["profile"], "chrome-windows")
        self.assertEqual(data["key"], "key-1")
        self.assertEqual(data["handoff_token"], "<REDACTED>")
        self.assertFalse(data["cookies_set"])
        args, kwargs = mocked.call_args
        self.assertEqual(args[1], "AUTH_SECRET")
        self.assertEqual(kwargs["key"], "key-1")

    def test_cli_handoff_create_minimal_headers_flag(self):
        out = io.StringIO()
        with patch(
            "discord_identity.cli.create_handoff_token",
            return_value=HandoffToken(key="key-1", handoff_token="HANDOFF_SECRET"),
        ) as mocked:
            with contextlib.redirect_stdout(out):
                code = cli.main(
                    [
                        "handoff",
                        "create",
                        "chrome-windows",
                        "--token",
                        "AUTH_SECRET",
                        "--key",
                        "key-1",
                        "--minimal-headers",
                        "--confirm-live",
                    ]
                )
        self.assertEqual(code, 0)
        self.assertNotIn("AUTH_SECRET", out.getvalue())
        self.assertNotIn("HANDOFF_SECRET", out.getvalue())
        args, kwargs = mocked.call_args
        self.assertEqual(args[1], "AUTH_SECRET")
        self.assertTrue(kwargs["minimal_headers"])

    def test_cli_handoff_exchange_redacts_token(self):
        out = io.StringIO()
        with patch(
            "discord_identity.cli.exchange_handoff_token",
            return_value=HandoffResult(
                token="NEW_TOKEN",
                user={"id": "123456789012345678"},
                cookies="__dcfduid=new; __sdcfduid=new2",
            ),
        ) as mocked:
            with contextlib.redirect_stdout(out):
                code = cli.main(
                    [
                        "handoff",
                        "exchange",
                        "discord-desktop-stable-windows",
                        "--key",
                        "key-1",
                        "--handoff-token",
                        "HANDOFF_SECRET",
                        "--confirm-live",
                    ]
                )
        self.assertEqual(code, 0)
        self.assertNotIn("NEW_TOKEN", out.getvalue())
        self.assertNotIn("HANDOFF_SECRET", out.getvalue())
        self.assertIn("<REDACTED>", out.getvalue())
        data = json.loads(out.getvalue())
        self.assertEqual(data["profile"], "discord-desktop-stable-windows")
        self.assertEqual(data["token"], "<REDACTED>")
        self.assertEqual(data["user"]["id"], "123456789012345678")
        self.assertTrue(data["cookies_set"])
        args, kwargs = mocked.call_args
        self.assertEqual(kwargs["key"], "key-1")
        self.assertEqual(kwargs["handoff_token"], "HANDOFF_SECRET")

    def test_cli_handoff_flow_redacts_token_and_keeps_profiles(self):
        out = io.StringIO()
        with patch(
            "discord_identity.cli.handoff_identity",
            return_value=HandoffResult(
                token="NEW_TOKEN",
                user={"id": "7"},
                cookies="__dcfduid=x",
            ),
        ) as mocked:
            with contextlib.redirect_stdout(out):
                code = cli.main(
                    [
                        "handoff",
                        "flow",
                        "chrome-windows",
                        "discord-desktop-stable-windows",
                        "--token",
                        "AUTH_SECRET",
                        "--key",
                        "key-7",
                        "--confirm-live",
                    ]
                )
        self.assertEqual(code, 0)
        self.assertNotIn("NEW_TOKEN", out.getvalue())
        self.assertNotIn("AUTH_SECRET", out.getvalue())
        data = json.loads(out.getvalue())
        self.assertEqual(data["source_profile"], "chrome-windows")
        self.assertEqual(data["target_profile"], "discord-desktop-stable-windows")
        self.assertEqual(data["key"], "key-7")
        self.assertEqual(data["token"], "<REDACTED>")
        args, kwargs = mocked.call_args
        self.assertEqual(args[0].profile.id, "chrome-windows")
        self.assertEqual(args[1].profile.id, "discord-desktop-stable-windows")
        self.assertEqual(args[2], "AUTH_SECRET")
        self.assertEqual(kwargs["key"], "key-7")

    def test_cli_handoff_requires_confirm_live(self):
        err = io.StringIO()
        with patch(
            "discord_identity.cli.create_handoff_token",
            side_effect=AssertionError("must not call network"),
        ):
            with contextlib.redirect_stderr(err):
                code = cli.main(
                    [
                        "handoff",
                        "create",
                        "chrome-windows",
                        "--token",
                        "AUTH_SECRET",
                    ]
                )
        self.assertEqual(code, 2)
        self.assertIn("--confirm-live", err.getvalue())
        self.assertNotIn("AUTH_SECRET", err.getvalue())

    def test_cli_handoff_error_does_not_leak_token(self):
        err = io.StringIO()
        with patch(
            "discord_identity.cli.create_handoff_token",
            side_effect=HandoffError(
                400,
                50035,
                "Invalid Form Body",
                {"key": {"_errors": [{"code": "BASE_TYPE_REQUIRED"}]}},
            ),
        ):
            with contextlib.redirect_stderr(err):
                code = cli.main(
                    [
                        "handoff",
                        "create",
                        "chrome-windows",
                        "--token",
                        "AUTH_SECRET",
                        "--confirm-live",
                    ]
                )
        self.assertEqual(code, 1)
        self.assertNotIn("AUTH_SECRET", err.getvalue())
        data = json.loads(err.getvalue())
        self.assertEqual(data["status"], 400)
        self.assertEqual(data["code"], 50035)
        self.assertEqual(data["message"], "Invalid Form Body")


if __name__ == "__main__":
    unittest.main()
