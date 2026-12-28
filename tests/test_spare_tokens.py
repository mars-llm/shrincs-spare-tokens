"""Unit tests for the shrincs-spare-tokens budget gate and preference store."""
from __future__ import annotations

import importlib.util
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

_SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "shrincs-spare-tokens" / "scripts" / "spare_tokens.py"
_SPEC = importlib.util.spec_from_file_location("spare_tokens", _SCRIPT)
assert _SPEC and _SPEC.loader
spare_tokens = importlib.util.module_from_spec(_SPEC)
sys.modules["spare_tokens"] = spare_tokens
_SPEC.loader.exec_module(spare_tokens)


class _FakeHttpResponse:
    def __init__(self, status: int, body: dict) -> None:
        self.status = status
        self._raw = json.dumps(body).encode("utf-8")

    def read(self, _n: int = -1) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False


class SpareTokensTests(unittest.TestCase):
    def _prefs(self, **overrides) -> dict:
        base = {
            "window_hours": 5,
            "trigger_minutes_before_reset": 30,
            "unit": "credits",
            "window_limit": 100.0,
            "window_buffer_pct": 10.0,
            "weekly_limit": 1000.0,
            "weekly_reserve_pct": 20.0,
            "min_task_budget": 5.0,
            "task_strategy": "reviews_first",
            "max_tasks_per_window": 1,
            "pinned_protocol_version": "0.3.12",
            "dry_run_default": True,
        }
        base.update(overrides)
        return spare_tokens.validate_preferences(base)

    def test_run_when_in_final_window_and_both_buffers_respected(self) -> None:
        res = spare_tokens.evaluate_budget(self._prefs(), minutes_left=22, window_remaining=24, weekly_remaining=310)
        self.assertEqual(res["decision"], "RUN")
        self.assertEqual(res["usable_5h"], 14.0)
        self.assertEqual(res["usable_weekly"], 110.0)
        self.assertEqual(res["spendable"], 14.0)
        self.assertTrue(res["protected_buffers_untouched"])

    def test_skip_outside_trigger_window(self) -> None:
        res = spare_tokens.evaluate_budget(self._prefs(), minutes_left=45, window_remaining=50, weekly_remaining=500)
        self.assertEqual(res["decision"], "SKIP")
        self.assertEqual(res["reason"], "window_not_in_final_30m")

    def test_skip_protects_weekly_reserve(self) -> None:
        res = spare_tokens.evaluate_budget(self._prefs(), minutes_left=20, window_remaining=40, weekly_remaining=202)
        self.assertEqual(res["decision"], "SKIP")
        self.assertEqual(res["reason"], "weekly_reserve_protected")
        self.assertEqual(res["usable_weekly"], 2.0)

    def test_skip_protects_5h_buffer(self) -> None:
        res = spare_tokens.evaluate_budget(self._prefs(), minutes_left=15, window_remaining=12, weekly_remaining=600)
        self.assertEqual(res["decision"], "SKIP")
        self.assertEqual(res["reason"], "window_buffer_protected")
        self.assertEqual(res["usable_5h"], 2.0)

    def test_skip_when_weekly_remaining_missing(self) -> None:
        res = spare_tokens.evaluate_budget(self._prefs(), minutes_left=15, window_remaining=40, weekly_remaining=None)
        self.assertEqual(res["decision"], "SKIP")
        self.assertEqual(res["reason"], "missing_weekly_remaining")

    def test_no_weekly_limit_uses_5h_surplus_only(self) -> None:
        res = spare_tokens.evaluate_budget(self._prefs(weekly_limit=None), minutes_left=15, window_remaining=20)
        self.assertEqual(res["decision"], "RUN")
        self.assertEqual(res["spendable"], 10.0)

    def test_rejects_secret_keys_and_bad_values(self) -> None:
        with self.assertRaises(ValueError):
            spare_tokens.validate_preferences({"api_key": "nope"})
        with self.assertRaises(ValueError):
            spare_tokens.validate_preferences({"weekly_reserve_pct": 120})
        with self.assertRaises(ValueError):
            spare_tokens.validate_preferences({"window_limit": float("nan")})

    def test_cli_init_status_and_live_check(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / "preferences.json"
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = spare_tokens.main(["--config", str(cfg), "status"])
            self.assertEqual(rc, spare_tokens.EXIT_SKIP)

            buf.seek(0)
            buf.truncate()
            with redirect_stdout(buf):
                rc_init = spare_tokens.main([
                    "--config", str(cfg), "init",
                    "--window-limit", "100", "--weekly-limit", "1000",
                    "--weekly-reserve-pct", "20", "--window-buffer-pct", "10",
                ])
            self.assertEqual(rc_init, 0)
            self.assertEqual(cfg.stat().st_mode & 0o777, 0o600)

            fake_resp = _FakeHttpResponse(200, {"mode": "normal", "protocol": {"version": "0.3.12", "sha256": "a" * 64}, "pauses": []})
            buf.seek(0)
            buf.truncate()
            with mock.patch.object(spare_tokens.urllib.request, "urlopen", return_value=fake_resp), redirect_stdout(buf):
                rc_chk = spare_tokens.main([
                    "--config", str(cfg), "check",
                    "--minutes-left", "22", "--window-remaining", "24", "--weekly-remaining", "310",
                    "--check-live", "--dry-run",
                ])
            self.assertEqual(rc_chk, spare_tokens.EXIT_RUN)
            out = json.loads(buf.getvalue())
            self.assertEqual(out["decision"], "RUN")
            self.assertTrue(out["dry_run"])
            self.assertEqual(out["shrincs_status"]["protocol_version"], "0.3.12")

            paused_resp = _FakeHttpResponse(200, {"mode": "paused", "protocol": {"version": "0.3.12", "sha256": "a" * 64}})
            buf.seek(0)
            buf.truncate()
            with mock.patch.object(spare_tokens.urllib.request, "urlopen", return_value=paused_resp), redirect_stdout(buf):
                rc_p = spare_tokens.main([
                    "--config", str(cfg), "check",
                    "--minutes-left", "22", "--window-remaining", "24", "--weekly-remaining", "310",
                    "--check-live",
                ])
            self.assertEqual(rc_p, spare_tokens.EXIT_SKIP)
            self.assertEqual(json.loads(buf.getvalue())["reason"], "shrincs_mode_paused")

    def test_cli_summary_format_run_and_skip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / "preferences.json"
            with redirect_stdout(io.StringIO()):
                rc_init = spare_tokens.main([
                    "--config", str(cfg), "init",
                    "--window-limit", "100", "--weekly-limit", "1000",
                    "--weekly-reserve-pct", "20", "--window-buffer-pct", "10",
                ])
            self.assertEqual(rc_init, 0)

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc_run = spare_tokens.main([
                    "--config", str(cfg), "check",
                    "--minutes-left", "22", "--window-remaining", "24", "--weekly-remaining", "310",
                    "--dry-run", "--format", "summary",
                ])
            self.assertEqual(rc_run, spare_tokens.EXIT_RUN)
            text = buf.getvalue().strip().splitlines()
            self.assertEqual(text[0], "DECISION: RUN")
            self.assertEqual(text[1], "WINDOW: 22m left (trigger <= 30m)")
            self.assertEqual(text[2], "SURPLUS: spendable=14 credits (5h_usable=14, weekly_usable=110, protected_buffers_untouched=true)")
            self.assertEqual(text[3], "SHRINCS_STATUS: not checked")
            self.assertEqual(text[4], "ACTION: dry-run")

            buf.seek(0)
            buf.truncate()
            with redirect_stdout(buf):
                rc_skip = spare_tokens.main([
                    "--config", str(cfg), "check",
                    "--minutes-left", "22", "--window-remaining", "24", "--weekly-remaining", "195",
                    "--dry-run", "--format", "summary",
                ])
            self.assertEqual(rc_skip, spare_tokens.EXIT_SKIP)
            self.assertTrue(buf.getvalue().startswith("DECISION: SKIP (weekly_reserve_protected)\n"))

    def test_protocol_mismatch_fails_closed_unless_allowed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / "preferences.json"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(spare_tokens.main(["--config", str(cfg), "init", "--protocol-version", "0.3.12"]), 0)
            drift_resp = _FakeHttpResponse(200, {"mode": "normal", "protocol": {"version": "0.3.13", "sha256": "b" * 64}})
            buf = io.StringIO()
            with mock.patch.object(spare_tokens.urllib.request, "urlopen", return_value=drift_resp), redirect_stdout(buf):
                rc = spare_tokens.main([
                    "--config", str(cfg), "check",
                    "--minutes-left", "22", "--window-remaining", "24", "--weekly-remaining", "310",
                    "--check-live",
                ])
            self.assertEqual(rc, spare_tokens.EXIT_SKIP)
            self.assertEqual(json.loads(buf.getvalue())["reason"], "protocol_mismatch_0.3.13_vs_0.3.12")

            drift_resp2 = _FakeHttpResponse(200, {"mode": "normal", "protocol": {"version": "0.3.13", "sha256": "b" * 64}})
            buf.seek(0)
            buf.truncate()
            with mock.patch.object(spare_tokens.urllib.request, "urlopen", return_value=drift_resp2), redirect_stdout(buf):
                rc2 = spare_tokens.main([
                    "--config", str(cfg), "check",
                    "--minutes-left", "22", "--window-remaining", "24", "--weekly-remaining", "310",
                    "--check-live", "--allow-protocol-drift",
                ])
            self.assertEqual(rc2, spare_tokens.EXIT_RUN)
            self.assertIn("protocol_warning", json.loads(buf.getvalue()))

    def test_rejects_symlink_config_and_unsafe_status_urls(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            real_cfg = Path(td) / "real.json"
            real_cfg.write_text("{}", encoding="utf-8")
            link_cfg = Path(td) / "link.json"
            link_cfg.symlink_to(real_cfg)
            with self.assertRaises(ValueError):
                spare_tokens.load_preferences(link_cfg)
            with self.assertRaises(ValueError):
                spare_tokens.save_preferences(link_cfg, self._prefs())

        self.assertEqual(spare_tokens.fetch_shrincs_status("file:///etc/passwd")["mode"], "invalid_url")
        self.assertEqual(spare_tokens.fetch_shrincs_status("http://shrincs.review/api/v1/status")["mode"], "invalid_url")

    def test_live_default_and_dry_run_override(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / "preferences.json"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(spare_tokens.main(["--config", str(cfg), "init", "--live-default"]), 0)
            self.assertFalse(spare_tokens.load_preferences(cfg)["dry_run_default"])

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = spare_tokens.main([
                    "--config", str(cfg), "check",
                    "--minutes-left", "22", "--window-remaining", "24", "--weekly-remaining", "310",
                    "--dry-run",
                ])
            self.assertEqual(rc, spare_tokens.EXIT_RUN)
            self.assertTrue(json.loads(buf.getvalue())["dry_run"])


if __name__ == "__main__":
    unittest.main()
