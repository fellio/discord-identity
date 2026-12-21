from __future__ import annotations

import base64
import json
import subprocess
import sys
import unittest
from pathlib import Path

from discord_identity import (
    Identity,
    get_profile,
    list_profiles,
    refresh_profile,
)
from discord_identity.properties import CLIENT_MOD_BITS

ROOT = Path(__file__).resolve().parents[1]


class CatalogTests(unittest.TestCase):
    def test_expected_profiles_exist(self):
        ids = {p.id for p in list_profiles()}
        required = {
            "chrome-windows",
            "chrome-macos",
            "chrome-linux",
            "brave-windows",
            "edge-windows",
            "firefox-windows",
            "safari-macos",
            "safari-ios",
            "opera-windows",
            "vivaldi-windows",
            "samsung-internet-android",
            "discord-desktop-stable-windows",
            "discord-desktop-stable-macos",
            "discord-desktop-stable-linux",
            "discord-desktop-ptb-windows",
            "discord-desktop-canary-windows",
            "discord-desktop-development-windows",
            "discord-phoenix-stable-windows",
            "discord-phoenix-ptb-windows",
            "discord-phoenix-canary-windows",
            "discord-phoenix-development-windows",
            "discord-android",
            "discord-ios",
            "chrome-android",
            "firefox-android",
            "samsung-internet-android",
        }
        self.assertTrue(required.issubset(ids), required - ids)

    def test_aliases(self):
        self.assertEqual(get_profile("standard-windows").id, "discord-desktop-stable-windows")
        self.assertEqual(get_profile("phoenix-windows").id, "discord-phoenix-stable-windows")
        self.assertEqual(get_profile("samsung").id, "samsung-internet-android")
        self.assertEqual(get_profile("iphone").id, "discord-ios")

    def test_all_profiles_generate_coherent_identity(self):
        for profile in list_profiles():
            with self.subTest(profile=profile.id):
                identity = Identity(profile)
                props = identity.super_properties()
                headers = identity.rest_headers("TOKEN", json_body=True)
                gateway = identity.gateway_identify("TOKEN")

                self.assertEqual(headers["User-Agent"], profile.user_agent)
                self.assertEqual(
                    json.loads(base64.b64decode(headers["X-Super-Properties"])), props
                )
                self.assertIn("client_launch_id", props)
                self.assertIn("launch_signature", props)
                self.assertIn("client_heartbeat_session_id", props)
                self.assertEqual(props["client_app_state"], profile.default_app_state)
                self.assertIn("properties", gateway["d"])
                self.assertEqual(gateway["d"]["token"], "TOKEN")
                self.assertEqual(
                    gateway["d"]["properties"]["is_fast_connect"], False
                )
                self.assertEqual(
                    gateway["d"]["properties"]["gateway_connect_reasons"], "AppSkeleton"
                )

                if profile.kind in ("web", "desktop"):
                    self.assertEqual(props["browser_user_agent"], profile.user_agent)
                    uuid_value = __import__("uuid").UUID(props["launch_signature"])
                    self.assertEqual(uuid_value.int & CLIENT_MOD_BITS, 0)
                else:
                    self.assertEqual(props["browser_user_agent"], "")
                    self.assertTrue(props["launch_signature"].isdigit())
                    self.assertIn("device_vendor_id", props)
                    self.assertIn("client_build_number", props)

    def test_web_browser_detection_matches_discord(self):
        self.assertEqual(get_profile("brave-windows").browser, "Chrome")
        self.assertEqual(get_profile("brave-windows").user_agent.split()[0], "Mozilla/5.0")
        self.assertIn("Brave", get_profile("brave-windows").hint_dict()["Sec-CH-UA"])
        self.assertEqual(get_profile("edge-windows").browser, "Edge")
        self.assertIn("Edg/", get_profile("edge-windows").user_agent)
        self.assertEqual(get_profile("firefox-windows").browser, "Firefox")
        self.assertEqual(get_profile("firefox-windows").hint_dict().get("TE"), "trailers")
        self.assertNotIn("Sec-CH-UA", get_profile("firefox-windows").hint_dict())
        self.assertEqual(get_profile("safari-ios").browser, "Mobile Safari")
        self.assertNotIn("Sec-CH-UA", get_profile("safari-ios").hint_dict())
        self.assertEqual(
            get_profile("samsung-internet-android").browser, "Android Chrome"
        )
        self.assertIn(
            "Samsung Internet",
            get_profile("samsung-internet-android").hint_dict()["Sec-CH-UA"],
        )

    def test_mobile_app_versions(self):
        android = get_profile("discord-android")
        self.assertEqual(android.user_agent, "Discord-Android/316011;RNA")
        self.assertEqual(android.client_build_number, 316011)
        props = Identity(android).super_properties()
        self.assertEqual(props["client_build_number"], 316011)
        self.assertEqual(props["os_sdk_version"], "34")
        self.assertEqual(props["design_id"], 2)
        self.assertEqual(props["client_app_state"], "active")

        ios = get_profile("discord-ios")
        self.assertIn("CFNetwork/", ios.user_agent)
        self.assertEqual(ios.browser, "Discord iOS")
        self.assertEqual(Identity(ios).super_properties()["client_app_state"], "active")

    def test_web_profile_overrides_recompute_hints_and_tls(self):
        ua = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
        )
        chrome = get_profile(
            "chrome-windows",
            browser_version="142.0.0.0",
            browser_major=142,
            user_agent=ua,
        )
        self.assertEqual(chrome.browser_version, "142.0.0.0")
        self.assertEqual(chrome.browser_major, 142)
        self.assertEqual(chrome.tls_impersonate, "chrome142")
        self.assertEqual(
            chrome.hint_dict()["Sec-CH-UA"],
            '"Chromium";v="142", "Google Chrome";v="142", "Not_A Brand";v="99"',
        )

        brave = get_profile("brave-windows", user_agent=ua)
        self.assertEqual(brave.browser_major, 142)
        self.assertEqual(brave.tls_impersonate, "chrome142")
        self.assertIn('"Brave";v="142"', brave.hint_dict()["Sec-CH-UA"])

        firefox = get_profile("firefox-windows", browser_major=162)
        self.assertEqual(firefox.browser_version, "162.0")
        self.assertEqual(firefox.tls_impersonate, "firefox160")
        self.assertIn("Alt-Used", firefox.hint_dict())

        safari = get_profile("safari-macos", browser_major=26)
        self.assertEqual(safari.browser_version, "26.0")
        self.assertEqual(safari.tls_impersonate, "safari270")
        self.assertEqual(safari.hint_dict().get("Priority"), "u=3, i")

        ios_chrome = get_profile("chrome-ios", user_agent=(
            "Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/160.0.0.0 "
            "Mobile/15E148 Safari/604.1"
        ))
        self.assertEqual(ios_chrome.tls_impersonate, "safari270_ios")
        self.assertEqual(ios_chrome.hint_dict(), {})

    def test_desktop_and_mobile_user_agent_overrides(self):
        desktop = get_profile(
            "discord-desktop-stable-windows",
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) discord/1.0.9275 Chrome/152.0.7977.169 "
                "Electron/44.13.2 Safari/537.36"
            ),
        )
        self.assertEqual(desktop.client_version, "1.0.9275")
        self.assertEqual(desktop.browser_version, "44.13.2")
        self.assertEqual(desktop.browser_major, 152)
        self.assertEqual(desktop.tls_impersonate, "chrome152")
        self.assertIn("Chromium", desktop.hint_dict()["Sec-CH-UA"])

        phoenix = get_profile(
            "discord-phoenix-development-windows",
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) discord/2.0.101991 Chrome/152.0.7977.169 "
                "Electron/44.12.1 Safari/537.36"
            ),
        )
        self.assertEqual(phoenix.client_version, "2.0.101991")
        self.assertEqual(phoenix.native_build_number, 101991)
        self.assertEqual(phoenix.hint_dict(), {})

        android = get_profile("discord-android", user_agent="Discord-Android/316011;RNA")
        self.assertEqual(android.client_build_number, 316011)
        self.assertEqual(android.client_version, "316.11 - rn")
        self.assertEqual(android.tls_impersonate, "chrome131_android")

        ios = get_profile(
            "discord-ios", user_agent="Discord/58755 CFNetwork/1494.0.7 Darwin/23.4.0"
        )
        self.assertEqual(ios.client_build_number, 58755)
        self.assertEqual(ios.tls_impersonate, "safari270_ios")


class IdentityTests(unittest.TestCase):
    def test_headers_and_cookies(self):
        identity = Identity(
            get_profile("chrome-windows"),
            cookies="__dcfduid=a; __sdcfduid=b",
            fingerprint="fp",
            installation_id="inst",
        )
        headers = identity.rest_headers("TOKEN", json_body=True)
        self.assertEqual(headers["Authorization"], "TOKEN")
        self.assertEqual(headers["Cookie"], "__dcfduid=a; __sdcfduid=b")
        self.assertEqual(headers["X-Fingerprint"], "fp")
        self.assertEqual(headers["X-Installation-ID"], "inst")
        self.assertEqual(headers["Content-Type"], "application/json")
        no_fp = identity.rest_headers("TOKEN", include_fingerprint=False)
        self.assertNotIn("X-Fingerprint", no_fp)
        unauth = identity.unauthenticated_headers()
        self.assertIn("X-Fingerprint", unauth)
        self.assertNotIn("Authorization", unauth)
        gateway = identity.gateway_connect_headers()
        self.assertNotIn("Cookie", gateway)
        self.assertEqual(gateway["User-Agent"], identity.profile.user_agent)

    def test_mobile_app_omits_browser_headers(self):
        identity = Identity(
            get_profile("discord-android"),
            cookies="__dcfduid=a",
            fingerprint="fp",
        )
        headers = identity.rest_headers("TOKEN")
        self.assertNotIn("Origin", headers)
        self.assertNotIn("Referer", headers)
        self.assertNotIn("Sec-Fetch-Site", headers)
        self.assertNotIn("Cookie", headers)
        self.assertNotIn("X-Debug-Options", headers)
        self.assertNotIn("X-Discord-Timezone", headers)

    def test_gateway_identify(self):
        identity = Identity(
            get_profile("discord-desktop-stable-windows"),
            installation_id="inst-1",
            app_state="focused",
        )
        payload = identity.gateway_identify("TOKEN")
        self.assertEqual(payload["op"], 2)
        data = payload["d"]
        self.assertEqual(data["capabilities"], 1767421)
        self.assertEqual(data["properties"]["browser"], "Discord Client")
        self.assertEqual(data["properties"]["installation_id"], "inst-1")
        self.assertFalse(data["compress"])
        self.assertEqual(data["qos_token"], "CgIIAQ==")
        self.assertEqual(data["presence"]["status"], "unknown")
        self.assertFalse(data["presence"]["afk"])
        self.assertIn("zstd-stream", identity.gateway_url())

        mobile = Identity(get_profile("discord-android"))
        mobile_payload = mobile.gateway_identify("TOKEN")
        self.assertTrue(mobile_payload["d"]["compress"])
        self.assertEqual(mobile_payload["d"]["capabilities"], 161789)
        self.assertTrue(mobile_payload["d"]["presence"]["afk"])
        self.assertNotIn("compress", mobile.gateway_url())

    def test_heartbeat_rotation(self):
        identity = Identity(get_profile("chrome-macos"), heartbeat_ttl=10)
        first = identity.super_properties()["client_heartbeat_session_id"]
        launch = identity.launch_id
        self.assertFalse(identity.rotate_heartbeat_if_needed())
        self.assertTrue(identity.rotate_heartbeat_if_needed(force=True))
        second = identity.super_properties()["client_heartbeat_session_id"]
        self.assertNotEqual(first, second)
        self.assertEqual(identity.launch_id, launch)

    def test_experiments(self):
        identity = Identity(get_profile("chrome-windows"))
        identity.apply_experiments(
            {"fingerprint": "fp-1", "installation": "inst-1"},
            cookies={"__dcfduid": "a"},
        )
        self.assertEqual(identity.fingerprint, "fp-1")
        self.assertEqual(identity.installation_id, "inst-1")
        self.assertEqual(identity.cookies, "__dcfduid=a")

    def test_refresh_fallback_on_network_error(self):
        from unittest.mock import patch

        profile = get_profile("chrome-windows")
        with patch("discord_identity.fetch.urllib.request.urlopen", side_effect=OSError("down")):
            refreshed = refresh_profile("chrome-windows")
        self.assertEqual(refreshed.id, profile.id)
        self.assertEqual(refreshed.browser_version, profile.browser_version)


class CliTests(unittest.TestCase):
    def test_list(self):
        result = subprocess.run(
            [sys.executable, "-m", "discord_identity", "list"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("chrome-windows", result.stdout)
        self.assertIn("discord-android", result.stdout)

    def test_headers_redacts_token_by_default(self):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "discord_identity",
                "headers",
                "chrome-windows",
                "--token",
                "SUPER_SECRET_TOKEN",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertNotIn("SUPER_SECRET_TOKEN", result.stdout)
        self.assertIn("<REDACTED>", result.stdout)
        data = json.loads(result.stdout)
        self.assertEqual(data["rest_headers"]["Authorization"], "<REDACTED>")
        self.assertEqual(data["tls_impersonate"], "chrome154")


if __name__ == "__main__":
    unittest.main()
