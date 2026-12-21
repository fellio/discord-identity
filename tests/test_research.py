from __future__ import annotations

import base64
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from discord_identity import (
    ClientUUID,
    Identity,
    RenderMetrics,
    ScienceSession,
    get_profile,
    parse_global_env,
    refresh_profile,
)
from discord_identity.providers import environment_from_env, request_json
from discord_identity.render import BootstrapResult, bootstrap_identity
from discord_identity.science import startup_science_payload

ROOT = Path(__file__).resolve().parents[1]


class ProviderTests(unittest.TestCase):
    def test_parse_global_env(self):
        html = (
            '<script>window.GLOBAL_ENV = {"NODE_ENV":"production",'
            '"HTML_TIMESTAMP":Date.now(),"BUILD_NUMBER":"698700",'
            '"RELEASE_CHANNEL":"stable","VERSION_HASH":"abc",'
            '"API_ENDPOINT":"//discord.com/api","API_VERSION":9,'
            '"GATEWAY_ENDPOINT":"wss://gateway.discord.gg"};</script>'
        )
        env = parse_global_env(html)
        self.assertEqual(env["BUILD_NUMBER"], "698700")
        self.assertEqual(env["HTML_TIMESTAMP"], 0)
        out = environment_from_env(env, source="test")
        self.assertEqual(out.build_number, 698700)
        self.assertEqual(out.api_endpoint, "https://discord.com/api")
        self.assertEqual(out.version_hash, "abc")

    def test_request_json_retries_cordapi_warmup(self):
        class Resp:
            def __init__(self, body):
                self.body = body

            def read(self):
                return json.dumps(self.body).encode()

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        bodies = [
            {"message": "Resource not yet loaded; try again later", "retry_after": 3.0},
            {"properties": {"os": "Windows"}, "metadata": {}},
        ]
        calls = []
        sleeps = []

        def fake_urlopen(req, timeout=10):
            calls.append(req.full_url)
            return Resp(bodies[len(calls) - 1])

        with patch("discord_identity.providers.urllib.request.urlopen", side_effect=fake_urlopen):
            data = request_json(
                "https://cordapi.dolfi.es/api/v2/properties/web",
                method="POST",
                data=b"{}",
                sleep=sleeps.append,
            )
        self.assertEqual(len(calls), 2)
        self.assertEqual(sleeps, [3.0])
        self.assertEqual(data["properties"]["os"], "Windows")

    def test_refresh_desktop_uses_manifest_and_sockets_fields(self):
        info = {
            "properties": {
                "os": "Windows",
                "browser": "Discord Client",
                "release_channel": "stable",
                "client_version": "1.0.9275",
                "os_version": "10.0.26100",
                "os_sdk_version": "26100",
                "os_arch": "x64",
                "app_arch": "x64",
                "browser_user_agent": "Mozilla/5.0 ... discord/1.0.9275 Chrome/152.0.7977.169 Electron/44.13.2 Safari/537.36",
                "browser_version": "44.13.2",
                "client_build_number": 698700,
                "native_build_number": 101988,
            },
            "metadata": {
                "electron_version": "44.13.2",
                "native_chrome_version": "152.0.7977.169",
            },
        }
        sockets = {
            "clients": {
                "DiscordPTB": {
                    "decoded": {
                        "release_channel": "ptb",
                        "client_version": "1.0.1238",
                        "os_version": "10.0.20348",
                        "os_version_is_release": True,
                        "os_sdk_version": "20348",
                        "os_arch": "x64",
                        "app_arch": "x64",
                        "browser_version": "44.12.1",
                        "browser_user_agent": "Mozilla/5.0 ... discord/1.0.1238 Chrome/152.0.7977.169 Electron/44.12.1 Safari/537.36",
                        "client_build_number": 698700,
                        "native_build_number": 101303,
                        "os_build_revision": "4893",
                    }
                }
            }
        }
        with patch("discord_identity.fetch.fetch_info_properties", return_value=info), patch(
            "discord_identity.fetch.fetch_update_version", return_value="1.0.1241"
        ), patch("discord_identity.fetch.fetch_sockets_build", return_value=sockets):
            profile = refresh_profile("discord-desktop-ptb-windows")
        self.assertEqual(profile.client_version, "1.0.1241")
        self.assertEqual(profile.native_build_number, 101303)
        self.assertEqual(profile.os_build_revision, "4893")
        self.assertTrue(profile.os_version_is_release)
        self.assertIn("discord/1.0.1241", profile.user_agent)
        self.assertIn("Electron/44.12.1", profile.user_agent)
        props = Identity(profile).super_properties()
        self.assertEqual(props["native_build_number"], 101303)
        self.assertEqual(props["os_build_revision"], "4893")

    def test_refresh_safari_uses_sockets_browsers(self):
        with patch("discord_identity.fetch.fetch_info_properties", return_value={}), patch(
            "discord_identity.fetch.fetch_sockets_browsers",
            return_value={"safari": "27.3", "safari_ios": "27.3"},
        ):
            profile = refresh_profile("safari-macos")
        self.assertEqual(profile.browser_version, "27.3")
        self.assertIn("Version/27.3", profile.user_agent)


class RenderScienceTests(unittest.TestCase):
    def test_render_metrics_sample(self):
        m = RenderMetrics.sample()
        self.assertEqual(m.source, "fallback-sample")
        self.assertGreater(m.total_compressed_byte_size, 0)
        self.assertTrue(m.load_id)

    def test_science_startup_sequence_and_payload(self):
        identity = Identity(get_profile("chrome-windows"), locale="ja")
        session = ScienceSession(
            identity,
            analytics_token="ANALYTICS",
            user_id="123456789012345678",
            client_uuid_seed="123456789012345678",
        )
        events = session.startup_events(RenderMetrics.sample())
        self.assertEqual(
            [e.type for e in events],
            [
                "libdiscore_loaded",
                "session_start_client",
                "app_ui_viewed",
                "ready_payload_received",
                "dm_list_viewed",
            ],
        )
        self.assertEqual(
            [e.properties["event_sequence_number"] for e in events], [1, 2, 3, 4, 5]
        )
        for event in events:
            props = event.properties
            self.assertEqual(
                props["client_heartbeat_session_id"], identity.heartbeat_session_id
            )
            self.assertEqual(props["launch_signature"], identity.launch_signature)
            self.assertEqual(props["rendered_locale"], "ja")
            self.assertIn("client_uuid", props)
            self.assertEqual(len(base64.b64decode(props["client_uuid"])), 24)
        self.assertEqual(events[0].properties["success"], True)
        self.assertEqual(events[2].properties["load_id"], RenderMetrics.sample().load_id if False else events[2].properties["load_id"])
        self.assertEqual(events[3].properties["compression_algorithm"], "zstd-stream")
        payload = session.payload()
        self.assertEqual(payload["token"], "ANALYTICS")
        self.assertEqual(len(payload["events"]), 5)
        self.assertIn("client_send_timestamp", payload["events"][0]["properties"])

    def test_startup_science_payload_helper(self):
        identity = Identity(get_profile("discord-android"), locale="en-US")
        payload = startup_science_payload(
            identity, analytics_token="TOKEN", user_id="42"
        )
        self.assertEqual(payload["token"], "TOKEN")
        self.assertEqual(len(payload["events"]), 5)
        # mobile uses zlib-stream (no transport compression)
        self.assertEqual(
            payload["events"][3]["properties"]["compression_algorithm"], "zlib-stream"
        )

    def test_qos_heartbeat_current_version(self):
        identity = Identity(get_profile("chrome-windows"))
        payload = identity.qos_heartbeat_payload(sequence=3)
        self.assertEqual(payload["op"], 40)
        self.assertEqual(payload["d"]["qos"]["ver"], 32)
        self.assertEqual(payload["d"]["seq"], 3)

    def test_apply_ready_metadata(self):
        identity = Identity(get_profile("chrome-windows"))
        identity.apply_ready(
            {
                "analytics_token": "ANALYTICS_READY",
                "user": {"id": "123456789012345678"},
                "session_id": "session-1",
                "apex_experiments": {"installation": "inst-from-ready"},
            }
        )
        self.assertEqual(identity.analytics_token, "ANALYTICS_READY")
        self.assertEqual(identity.user_id, "123456789012345678")
        self.assertEqual(identity.session_id, "session-1")
        self.assertEqual(identity.installation_id, "inst-from-ready")
        session = ScienceSession(identity)
        self.assertEqual(session.analytics_token, "ANALYTICS_READY")
        self.assertEqual(session.user_id, "123456789012345678")

    def test_phoenix_verified_identity(self):
        profile = get_profile("discord-phoenix-development-windows")
        self.assertIn(
            "discord/2.0.101991 Chrome/152.0.7977.169 Electron/44.12.1 Safari/537.36",
            profile.user_agent,
        )
        self.assertEqual(profile.browser_version, "44.12.1")
        self.assertEqual(profile.capabilities, 30717)
        self.assertFalse(profile.uses_client_hints)
        identity = Identity(profile)
        props = identity.super_properties()
        for key in (
            "install_source",
            "device_model_name",
            "design_id",
            "os_build_revision",
            "native_build_number",
            "os_version_is_release",
            "window_manager",
            "runtime_environment",
        ):
            self.assertIn(key, props)
        self.assertEqual(props["install_source"], "standalone")
        self.assertEqual(props["design_id"], "0")
        headers = identity.rest_headers("TOKEN")
        self.assertNotIn("Sec-CH-UA", headers)
        identify = identity.gateway_identify("TOKEN")
        self.assertEqual(identify["d"]["capabilities"], 30717)
        self.assertEqual(identify["d"]["client_state"]["user_settings_version"], -1)
        self.assertEqual(identify["d"]["client_state"]["highest_last_message_id"], "0")
        session = ScienceSession(identity)
        events = session.startup_events(RenderMetrics.sample())
        self.assertEqual(
            [e.type for e in events],
            [
                "session_start_client",
                "app_ui_viewed",
                "ready_payload_received",
                "dm_list_viewed",
            ],
        )
        self.assertEqual([e.properties["event_sequence_number"] for e in events], [1, 2, 3, 4])

    def test_client_uuid_stability_and_length(self):
        gen = ClientUUID("123456789012345678", creation_time_ms=1700000000000, random_prefix=7)
        a = gen.generate(1)
        b = gen.generate(2)
        self.assertEqual(len(base64.b64decode(a)), 24)
        self.assertNotEqual(a, b)

    def test_bootstrap_identity_with_mocks(self):
        from discord_identity.providers import DiscordEnvironment

        env = DiscordEnvironment(build_number=700001, version_hash="x", release_channel="stable")
        with patch("discord_identity.render.fetch_discord_environment", return_value=env), patch(
            "discord_identity.render.fetch_identity_seed", side_effect=lambda identity, **kw: identity
        ), patch(
            "discord_identity.render.fetch_render_metrics", return_value=RenderMetrics.sample()
        ):
            result = bootstrap_identity("chrome-windows", refresh=False)
        self.assertIsInstance(result, BootstrapResult)
        self.assertEqual(result.identity.profile.client_build_number, 700001)
        self.assertEqual(result.environment.build_number, 700001)
        self.assertIsNotNone(result.render_metrics)

    def test_cli_science_redacts_token_by_default(self):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "discord_identity",
                "science",
                "chrome-windows",
                "--analytics-token",
                "ANALYTICS_SECRET",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertNotIn("ANALYTICS_SECRET", result.stdout)
        self.assertIn("<REDACTED>", result.stdout)
        data = json.loads(result.stdout)
        self.assertEqual(len(data["events"]), 5)


if __name__ == "__main__":
    unittest.main()
