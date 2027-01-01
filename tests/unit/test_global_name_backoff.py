"""Unit tests for global name update failure backoff."""

from contextlib import ExitStack
from unittest.mock import MagicMock, patch

import pytest
from app import AdsbIm


@pytest.fixture
def make_adsb_im(tmp_path):
    """Factory creating a real AdsbIm instance with mocked Data, System, and RouteManager."""

    def _factory(
        *,
        site_name="my-feeder",
        fqdn="old.adsb.im",
        fqdn_ip="192.168.1.10",
        fqdn_ext_ip="1.2.3.4",
        fqdn_used_site_name="my-feeder",
        fqdn_cert_state="created",
        local_address="192.168.1.20",
        ext_ip="1.2.3.4",
    ):
        env_values = {
            "site_name": MagicMock(value=site_name, valuestr=site_name, list_get=MagicMock(return_value=site_name)),
            "fqdn": MagicMock(value=fqdn, valuestr=fqdn),
            "fqdn_ip": MagicMock(value=fqdn_ip, valuestr=fqdn_ip),
            "fqdn_ext_ip": MagicMock(value=fqdn_ext_ip, valuestr=fqdn_ext_ip),
            "fqdn_used_site_name": MagicMock(value=fqdn_used_site_name, valuestr=fqdn_used_site_name),
            "fqdn_cert_state": MagicMock(value=fqdn_cert_state, valuestr=fqdn_cert_state),
            "dns_state": MagicMock(value=True, valuestr="True"),
            "tailscale_name": MagicMock(value="", valuestr=""),
            "zerotierid": MagicMock(value="", valuestr=""),
            "under_voltage": MagicMock(value=False, valuestr="False"),
        }

        def env_by_tags(tag):
            key = tag[0] if isinstance(tag, list) else tag
            if key not in env_values:
                env_values[key] = MagicMock(value="", valuestr="1.0.0")
            return env_values[key]

        with patch("app.Data") as mock_data_cls, patch("app.System") as mock_sys_cls, patch("app.RouteManager"):
            mock_data = MagicMock()
            mock_data.env_by_tags.side_effect = env_by_tags
            mock_data.version_file = str(tmp_path / "test_version")
            mock_data.proxy_routes = []
            mock_data.adsbim_api_url = "https://adsb.im/api"
            mock_data.previous_version = ""
            mock_data_cls.return_value = mock_data

            mock_sys = MagicMock()
            mock_sys.check_ip.return_value = ext_ip
            mock_sys_cls.return_value = mock_sys

            adsb_im = AdsbIm()
            adsb_im._d = mock_data
            adsb_im._system = mock_sys
            adsb_im.local_address = local_address
            return adsb_im, env_values

    return _factory


def _doh_response(ip="192.168.1.10"):
    resp = MagicMock()
    resp.json.return_value = {"Status": 0, "Answer": [{"data": ip}]}
    return resp


class TestGlobalNameBackoff:
    """Verify exponential backoff on repeated global name update failures."""

    def test_500_triggers_exponential_backoff_and_skips_retries_during_window(self, make_adsb_im):
        adsb_im, _ = make_adsb_im()
        now = 1000.0

        def fake_get_json(url, data=None, timeout=5.0):
            if data is None:
                return {"challenge": "AAAA"}, 200
            return {"error": "Internal server error"}, 500

        with ExitStack() as stack:
            mock_doh = stack.enter_context(patch("app.requests.get", return_value=_doh_response("192.168.1.10")))
            mock_api = stack.enter_context(patch("app.generic_get_json", side_effect=fake_get_json))
            stack.enter_context(patch("app.random.uniform", return_value=1.0))
            stack.enter_context(patch("app.time.monotonic", side_effect=lambda: now))

            # 1st failure: 10m (600s) backoff
            adsb_im._update_global_name_locked(False)
            assert adsb_im._global_name_failures == 1
            assert adsb_im._global_name_backoff_until == 1600.0
            assert mock_doh.call_count == 1
            assert mock_api.call_count == 2  # GET challenge + POST

            # 5 minutes later (within 10m backoff): skipped before DoH or API calls
            now = 1300.0
            adsb_im._update_global_name_locked(False)
            assert mock_doh.call_count == 1
            assert mock_api.call_count == 2

            # After 10m backoff expires: retries, 2nd failure -> 20m (1200s) backoff
            now = 1600.0
            adsb_im._update_global_name_locked(False)
            assert adsb_im._global_name_failures == 2
            assert adsb_im._global_name_backoff_until == 2800.0
            assert mock_doh.call_count == 2
            assert mock_api.call_count == 4

            # After 20m backoff expires: retries, 3rd failure -> 40m (2400s) backoff
            now = 2800.0
            adsb_im._update_global_name_locked(False)
            assert adsb_im._global_name_failures == 3
            assert adsb_im._global_name_backoff_until == 5200.0

    def test_every_minute_dns_check_respects_backoff(self, make_adsb_im):
        adsb_im, _ = make_adsb_im()
        wall_now = 10000.0
        mono_now = 1000.0
        adsb_im.next_dns_check = wall_now - 10
        adsb_im.next_global_name_update = wall_now + 12 * 3600

        def fake_get_json(url, data=None, timeout=5.0):
            if data is None:
                return {"challenge": "AAAA"}, 200
            return {"error": "Internal server error"}, 500

        class InlineThread:
            def __init__(self, target, args=(), **kwargs):
                self._target = target
                self._args = args

            def start(self):
                self._target(*self._args)

        with ExitStack() as stack:
            mock_doh = stack.enter_context(patch("app.requests.get", return_value=_doh_response("192.168.1.10")))
            mock_api = stack.enter_context(patch("app.generic_get_json", side_effect=fake_get_json))
            stack.enter_context(patch("app.random.uniform", return_value=1.0))
            stack.enter_context(patch("app.time.time", side_effect=lambda: wall_now))
            stack.enter_context(patch("app.time.monotonic", side_effect=lambda: mono_now))
            stack.enter_context(patch("app.threading.Thread", side_effect=InlineThread))
            stack.enter_context(patch.object(adsb_im, "track_planes_seen_per_day"))
            stack.enter_context(patch.object(adsb_im, "update_dns_state"))
            stack.enter_context(patch.object(adsb_im, "update_net_dev"))
            stack.enter_context(patch.object(adsb_im._sdrdevices, "ensure_populated"))
            stack.enter_context(patch.object(adsb_im._sdrdevices, "reboot_on_missing_sdr", return_value=False))
            stack.enter_context(patch.object(adsb_im.healthcheck, "check"))

            # First 5-minute DNS check triggers update and hits 500 -> 10m backoff
            adsb_im.every_minute()
            assert mock_doh.call_count == 1
            assert mock_api.call_count == 2
            assert adsb_im._global_name_failures == 1

            # 5 minutes later: DNS check fires again, but global name update is skipped
            wall_now += 300.0
            mono_now += 300.0
            adsb_im.every_minute()
            assert mock_doh.call_count == 1
            assert mock_api.call_count == 2

            # 10 minutes after first failure: backoff expired, DNS check retries
            wall_now += 300.0
            mono_now += 300.0
            adsb_im.every_minute()
            assert mock_doh.call_count == 2
            assert mock_api.call_count == 4
            assert adsb_im._global_name_failures == 2

    def test_backoff_caps_at_12_hours_with_jitter_bounds(self, make_adsb_im):
        adsb_im, _ = make_adsb_im()
        now = 1000.0

        with patch("app.time.monotonic", side_effect=lambda: now):
            for _ in range(20):
                delay = adsb_im._record_global_name_failure()
            # At cap (12h = 43200s), jitter keeps delay within +/-10%
            assert int(12 * 3600 * 0.9) <= delay <= int(12 * 3600 * 1.1)
            assert adsb_im._global_name_backoff_until == now + delay

    def test_update_global_name_skips_thread_creation_during_backoff(self, make_adsb_im):
        adsb_im, _ = make_adsb_im()
        adsb_im._global_name_failures = 1
        adsb_im._global_name_backoff_until = 1600.0

        with patch("app.time.monotonic", return_value=1300.0), patch("app.threading.Thread") as mock_thread:
            # Non-forced call skips spawning a background thread
            adsb_im.update_global_name(False)
            mock_thread.assert_not_called()

            # Forced call (e.g. site_name change or 12h refresh) bypasses backoff
            adsb_im.update_global_name(True)
            mock_thread.assert_called_once()
            mock_thread.return_value.start.assert_called_once()

    def test_force_update_bypasses_backoff_and_resets_on_success(self, make_adsb_im):
        adsb_im, env_values = make_adsb_im()
        adsb_im._global_name_failures = 4
        adsb_im._global_name_backoff_until = 9999.0

        def fake_get_json(url, data=None, timeout=5.0):
            if data is None:
                return {"challenge": "AAAA"}, 200
            return {"fqdn": "old.adsb.im", "action": "updated_dns"}, 200

        with ExitStack() as stack:
            stack.enter_context(patch("app.requests.get", return_value=_doh_response("192.168.1.10")))
            stack.enter_context(patch("app.generic_get_json", side_effect=fake_get_json))
            stack.enter_context(patch("app.time.monotonic", return_value=1300.0))
            stack.enter_context(patch("app.os.makedirs"))
            adsb_im._update_global_name_locked(True)

        assert adsb_im._global_name_failures == 0
        assert adsb_im._global_name_backoff_until == 0.0
        assert env_values["fqdn_ip"].value == "192.168.1.20"

    def test_no_update_needed_resets_prior_backoff(self, make_adsb_im):
        adsb_im, _ = make_adsb_im(fqdn_ip="192.168.1.20", local_address="192.168.1.20")
        adsb_im._global_name_failures = 3
        adsb_im._global_name_backoff_until = 1000.0

        with ExitStack() as stack:
            stack.enter_context(patch("app.requests.get", return_value=_doh_response("192.168.1.20")))
            mock_api = stack.enter_context(patch("app.generic_get_json"))
            stack.enter_context(patch("app.time.monotonic", return_value=1500.0))
            adsb_im._update_global_name_locked(False)

        mock_api.assert_not_called()
        assert adsb_im._global_name_failures == 0
        assert adsb_im._global_name_backoff_until == 0.0

    def test_firstboot_empty_200_resets_backoff(self, make_adsb_im):
        adsb_im, _ = make_adsb_im(site_name="", fqdn="", fqdn_used_site_name="")
        adsb_im._global_name_failures = 2
        adsb_im._global_name_backoff_until = 1000.0

        with patch("app.generic_get_json", return_value=({}, 200)), patch("app.time.monotonic", return_value=1500.0):
            adsb_im._update_global_name_locked(False)

        assert adsb_im._global_name_failures == 0
        assert adsb_im._global_name_backoff_until == 0.0

    @pytest.mark.parametrize(
        ("payload", "status"),
        [
            (None, -1),
            ({"error": "rate limited"}, 429),
            (None, 200),
            ({}, 200),
            ([], 200),
            ({"status": "ok"}, 200),
            ({"fqdn": None}, 200),
            ({"fqdn": "   "}, 200),
            ({"fqdn": 123}, 200),
        ],
    )
    def test_non_firstboot_error_or_empty_response_triggers_backoff(self, make_adsb_im, payload, status):
        adsb_im, env_values = make_adsb_im(site_name="my-feeder", fqdn="", fqdn_used_site_name="my-feeder")

        with ExitStack() as stack:
            stack.enter_context(patch("app.generic_get_json", return_value=(payload, status)))
            stack.enter_context(patch("app.random.uniform", return_value=1.0))
            stack.enter_context(patch("app.time.monotonic", return_value=1000.0))
            adsb_im._update_global_name_locked(False)

        assert adsb_im._global_name_failures == 1
        assert adsb_im._global_name_backoff_until == 1600.0
        assert env_values["fqdn"].value == ""

    def test_missing_ext_ip_does_not_trigger_backoff(self, make_adsb_im):
        adsb_im, _ = make_adsb_im(ext_ip=None)

        with ExitStack() as stack:
            stack.enter_context(patch("app.requests.get", return_value=_doh_response("192.168.1.10")))
            mock_api = stack.enter_context(patch("app.generic_get_json"))
            stack.enter_context(patch("app.time.monotonic", return_value=1000.0))
            adsb_im._update_global_name_locked(False)

        mock_api.assert_not_called()
        assert adsb_im._global_name_failures == 0
        assert adsb_im._global_name_backoff_until == 0.0
