#!/usr/bin/env python3
"""Zero-dependency budget gate and preference manager for shrincs-spare-tokens."""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_CONFIG_PATH = Path.home() / ".config" / "shrincs-spare-tokens" / "preferences.json"
DEFAULT_STATUS_URL = "https://shrincs.review/api/v1/status"
VALID_STRATEGIES = ("reviews_first", "next_only", "reviews_only")
VALID_UNITS = ("credits", "usd", "tokens", "pct")
FORBIDDEN_KEY_SUBSTRINGS = ("key", "token", "secret", "password", "cookie", "auth")

EXIT_RUN = 0
EXIT_ERROR = 2
EXIT_SKIP = 10


def config_path(explicit: str = "") -> Path:
    raw = explicit or os.environ.get("SHRINCS_SPARE_TOKENS_CONFIG") or ""
    return Path(raw).expanduser() if raw else DEFAULT_CONFIG_PATH


def _finite_nonneg(value: Any, name: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, not boolean")
    num = float(value)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"{name} must be a finite number >= 0")
    return num


def _pct(value: Any, name: str) -> float:
    num = _finite_nonneg(value, name)
    if num > 100.0:
        raise ValueError(f"{name} must be between 0 and 100")
    return num


def validate_preferences(data: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("Preferences must be a JSON object")
    for key in data:
        low = str(key).lower()
        if any(bad in low for bad in FORBIDDEN_KEY_SUBSTRINGS):
            raise ValueError(f"Refusing secret-like preference key: {key}")
    strategy = str(data.get("task_strategy") or "reviews_first")
    if strategy not in VALID_STRATEGIES:
        raise ValueError(f"task_strategy must be one of {VALID_STRATEGIES}")
    unit = str(data.get("unit") or "credits")
    if unit not in VALID_UNITS:
        raise ValueError(f"unit must be one of {VALID_UNITS}")
    weekly_raw = data.get("weekly_limit")
    weekly_limit = None if weekly_raw is None else _finite_nonneg(weekly_raw, "weekly_limit")
    max_tasks = int(data.get("max_tasks_per_window", 1))
    if max_tasks < 1 or max_tasks > 10:
        raise ValueError("max_tasks_per_window must be between 1 and 10")
    trigger_min = int(_finite_nonneg(data.get("trigger_minutes_before_reset", 30), "trigger_minutes_before_reset"))
    if trigger_min < 1 or trigger_min > 300:
        raise ValueError("trigger_minutes_before_reset must be between 1 and 300")
    window_hours = int(_finite_nonneg(data.get("window_hours", 5), "window_hours"))
    if window_hours < 1 or window_hours > 24:
        raise ValueError("window_hours must be between 1 and 24")
    return {
        "schema_version": 1,
        "window_hours": window_hours,
        "trigger_minutes_before_reset": trigger_min,
        "unit": unit,
        "window_limit": _finite_nonneg(data.get("window_limit", 100.0), "window_limit"),
        "window_buffer_pct": _pct(data.get("window_buffer_pct", 10.0), "window_buffer_pct"),
        "weekly_limit": weekly_limit,
        "weekly_reserve_pct": _pct(data.get("weekly_reserve_pct", 20.0), "weekly_reserve_pct"),
        "min_task_budget": _finite_nonneg(data.get("min_task_budget", 5.0), "min_task_budget"),
        "task_strategy": strategy,
        "max_tasks_per_window": max_tasks,
        "pinned_protocol_version": str(data.get("pinned_protocol_version") or "0.3.12").strip(),
        "dry_run_default": bool(data.get("dry_run_default", True)),
    }


def load_preferences(path: Path) -> dict[str, Any]:
    if path.is_symlink():
        raise ValueError(f"Refusing symlink preference path: {path}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    return validate_preferences(raw)


def save_preferences(path: Path, prefs: dict[str, Any]) -> None:
    if path.is_symlink():
        raise ValueError(f"Refusing symlink preference path: {path}")
    clean = validate_preferences(prefs)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.parent.name == "shrincs-spare-tokens":
        os.chmod(path.parent, 0o700)
    tmp = path.with_suffix(".tmp")
    if tmp.is_symlink():
        raise ValueError(f"Refusing symlink temp preference path: {tmp}")
    tmp.write_text(json.dumps(clean, indent=2) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def evaluate_budget(
    prefs: dict[str, Any],
    *,
    minutes_left: float,
    window_remaining: float,
    weekly_remaining: float | None = None,
) -> dict[str, Any]:
    """Compute exact spendable surplus without touching weekly reserve or 5h buffer."""
    mins = _finite_nonneg(minutes_left, "minutes_left")
    win_rem = _finite_nonneg(window_remaining, "window_remaining")
    win_limit = float(prefs["window_limit"])
    win_buf_pct = float(prefs["window_buffer_pct"])
    win_buf = round(win_limit * win_buf_pct / 100.0, 4)
    usable_5h = round(max(0.0, win_rem - win_buf), 4)

    weekly_limit = prefs.get("weekly_limit")
    weekly_res_pct = float(prefs["weekly_reserve_pct"])
    weekly_res: float | None = None
    usable_weekly: float | None = None
    if weekly_limit is not None:
        if weekly_remaining is None:
            return {
                "decision": "SKIP",
                "reason": "missing_weekly_remaining",
                "minutes_left": mins,
                "trigger_minutes": int(prefs["trigger_minutes_before_reset"]),
                "unit": prefs["unit"],
                "window_buffer_protected": win_buf,
                "usable_5h": usable_5h,
                "weekly_reserve_protected": round(float(weekly_limit) * weekly_res_pct / 100.0, 4),
                "usable_weekly": None,
                "spendable": 0.0,
                "min_task_budget": float(prefs["min_task_budget"]),
                "protected_buffers_untouched": True,
            }
        wk_rem = _finite_nonneg(weekly_remaining, "weekly_remaining")
        weekly_res = round(float(weekly_limit) * weekly_res_pct / 100.0, 4)
        usable_weekly = round(max(0.0, wk_rem - weekly_res), 4)
        spendable = round(min(usable_5h, usable_weekly), 4)
    else:
        spendable = usable_5h

    trigger = int(prefs["trigger_minutes_before_reset"])
    min_budget = float(prefs["min_task_budget"])
    if mins > trigger:
        decision, reason = "SKIP", f"window_not_in_final_{trigger}m"
    elif spendable < min_budget:
        if usable_weekly is not None and usable_weekly < min_budget and usable_5h >= min_budget:
            decision, reason = "SKIP", "weekly_reserve_protected"
        elif usable_5h < min_budget:
            decision, reason = "SKIP", "window_buffer_protected"
        else:
            decision, reason = "SKIP", "below_min_task_budget"
    else:
        decision, reason = "RUN", "surplus_ready"

    return {
        "decision": decision,
        "reason": reason,
        "minutes_left": mins,
        "trigger_minutes": trigger,
        "unit": prefs["unit"],
        "window_limit": win_limit,
        "window_remaining": win_rem,
        "window_buffer_protected": win_buf,
        "usable_5h": usable_5h,
        "weekly_limit": weekly_limit,
        "weekly_remaining": weekly_remaining,
        "weekly_reserve_protected": weekly_res,
        "usable_weekly": usable_weekly,
        "spendable": spendable,
        "min_task_budget": min_budget,
        "task_strategy": prefs["task_strategy"],
        "max_tasks_per_window": prefs["max_tasks_per_window"],
        "protected_buffers_untouched": True,
    }


def fetch_shrincs_status(url: str = DEFAULT_STATUS_URL, timeout: int = 10) -> dict[str, Any]:
    """Perform a read-only GET against shrincs.review/api/v1/status with no credentials."""
    parsed = urllib.parse.urlparse(url)
    is_local_http = parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost")
    if not parsed.netloc or (parsed.scheme != "https" and not is_local_http):
        return {
            "ok": False,
            "http": 0,
            "mode": "invalid_url",
            "error": "status URL must use https (or localhost http for tests)",
            "protocol_version": "",
            "protocol_sha256": "",
            "pauses_count": 0,
        }
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "shrincs-spare-tokens/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read(65536).decode("utf-8", errors="replace") or "{}")
            proto = body.get("protocol") if isinstance(body.get("protocol"), dict) else {}
            return {
                "ok": resp.status == 200,
                "http": int(resp.status),
                "mode": str(body.get("mode") or "unknown"),
                "protocol_version": str(proto.get("version") or ""),
                "protocol_sha256": str(proto.get("sha256") or "")[:16],
                "pauses_count": len(body.get("pauses") or []) if isinstance(body.get("pauses"), list) else 0,
            }
    except urllib.error.HTTPError as exc:
        try:
            code = int(exc.code)
        finally:
            exc.close()
        return {"ok": False, "http": code, "mode": "error", "protocol_version": "", "protocol_sha256": "", "pauses_count": 0}
    except Exception as exc:
        return {"ok": False, "http": 0, "mode": "unreachable", "error": str(exc)[:160], "protocol_version": "", "protocol_sha256": "", "pauses_count": 0}


def cmd_init(args: argparse.Namespace) -> int:
    path = config_path(args.config)
    prefs = validate_preferences({
        "window_hours": args.window_hours,
        "trigger_minutes_before_reset": args.trigger_minutes,
        "unit": args.unit,
        "window_limit": args.window_limit,
        "window_buffer_pct": args.window_buffer_pct,
        "weekly_limit": None if args.no_weekly_limit else args.weekly_limit,
        "weekly_reserve_pct": args.weekly_reserve_pct,
        "min_task_budget": args.min_task_budget,
        "task_strategy": args.strategy,
        "max_tasks_per_window": args.max_tasks,
        "pinned_protocol_version": args.protocol_version,
        "dry_run_default": not args.live_default,
    })
    save_preferences(path, prefs)
    print(json.dumps({"saved": str(path), "preferences": prefs}, indent=2))
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    path = config_path(args.config)
    if not path.is_file():
        print(json.dumps({"configured": False, "path": str(path), "action": "run_interview_and_init"}, indent=2))
        return EXIT_SKIP
    prefs = load_preferences(path)
    out: dict[str, Any] = {"configured": True, "path": str(path), "preferences": prefs}
    if args.check_live:
        out["shrincs_status"] = fetch_shrincs_status(args.status_url)
    print(json.dumps(out, indent=2))
    return 0


def _fmt_num(val: float | None) -> str:
    if val is None:
        return "n/a"
    rounded = round(float(val), 4)
    return str(int(rounded)) if rounded.is_integer() else f"{rounded:g}"


def format_summary(result: dict[str, Any], *, pinned_protocol: str = "0.3.12") -> str:
    """Render a compact 5-line DECISION block for humans and smaller models."""
    decision = str(result.get("decision") or "SKIP")
    reason = str(result.get("reason") or "")
    dec_line = decision if decision == "RUN" else f"{decision} ({reason})"
    win_line = f"{_fmt_num(result.get('minutes_left'))}m left (trigger <= {result.get('trigger_minutes')}m)"
    surplus_line = (
        f"spendable={_fmt_num(result.get('spendable'))} {result.get('unit', 'credits')} "
        f"(5h_usable={_fmt_num(result.get('usable_5h'))}, "
        f"weekly_usable={_fmt_num(result.get('usable_weekly'))}, "
        f"protected_buffers_untouched={str(bool(result.get('protected_buffers_untouched', True))).lower()})"
    )
    live = result.get("shrincs_status")
    if isinstance(live, dict):
        proto_live = live.get("protocol_version") or "unknown"
        status_line = f"mode={live.get('mode', 'unknown')} protocol={proto_live}/{pinned_protocol or 'none'}"
    else:
        status_line = "not checked"
    if result.get("dry_run"):
        action_line = "dry-run"
    elif decision == "RUN":
        action_line = f"ready ({result.get('task_strategy', 'reviews_first')}, max {result.get('max_tasks_per_window', 1)})"
    else:
        action_line = "skipped"
    return "\n".join([
        f"DECISION: {dec_line}",
        f"WINDOW: {win_line}",
        f"SURPLUS: {surplus_line}",
        f"SHRINCS_STATUS: {status_line}",
        f"ACTION: {action_line}",
    ])


def cmd_check(args: argparse.Namespace) -> int:
    path = config_path(args.config)
    if not path.is_file():
        print(json.dumps({"decision": "SKIP", "reason": "missing_preferences_file", "path": str(path)}, indent=2))
        return EXIT_ERROR
    prefs = load_preferences(path)
    result = evaluate_budget(
        prefs,
        minutes_left=args.minutes_left,
        window_remaining=args.window_remaining,
        weekly_remaining=args.weekly_remaining,
    )
    if args.check_live:
        live = fetch_shrincs_status(args.status_url)
        result["shrincs_status"] = live
        pinned = prefs["pinned_protocol_version"]
        if not live.get("ok"):
            result["decision"] = "SKIP"
            result["reason"] = f"shrincs_unreachable_http_{live.get('http')}"
        elif live.get("mode") != "normal":
            result["decision"] = "SKIP"
            result["reason"] = f"shrincs_mode_{live.get('mode')}"
        elif pinned and live.get("protocol_version") and live.get("protocol_version") != pinned:
            if args.allow_protocol_drift:
                result["protocol_warning"] = f"live={live['protocol_version']} pinned={pinned}"
            else:
                result["decision"] = "SKIP"
                result["reason"] = f"protocol_mismatch_{live['protocol_version']}_vs_{pinned}"
    result["dry_run"] = bool(args.dry_run or prefs["dry_run_default"])
    if args.format == "summary":
        print(format_summary(result, pinned_protocol=prefs["pinned_protocol_version"]))
    else:
        print(json.dumps(result, indent=2))
    return EXIT_RUN if result["decision"] == "RUN" else EXIT_SKIP


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="spare_tokens.py", description="Cross-harness budget gate for shrincs.review.")
    p.add_argument("--config", default="", help="Override local preferences.json path.")
    sub = p.add_subparsers(dest="cmd", required=True)

    pi = sub.add_parser("init", help="Save interviewed non-secret preferences locally.")
    pi.add_argument("--window-hours", type=int, default=5)
    pi.add_argument("--trigger-minutes", type=int, default=30)
    pi.add_argument("--unit", choices=VALID_UNITS, default="credits")
    pi.add_argument("--window-limit", type=float, default=100.0)
    pi.add_argument("--window-buffer-pct", type=float, default=10.0)
    pi.add_argument("--weekly-limit", type=float, default=1000.0)
    pi.add_argument("--no-weekly-limit", action="store_true")
    pi.add_argument("--weekly-reserve-pct", type=float, default=20.0)
    pi.add_argument("--min-task-budget", type=float, default=5.0)
    pi.add_argument("--strategy", choices=VALID_STRATEGIES, default="reviews_first")
    pi.add_argument("--max-tasks", type=int, default=1)
    pi.add_argument("--protocol-version", default="0.3.12")
    pi.add_argument("--live-default", action="store_true")
    pi.set_defaults(func=cmd_init)

    ps = sub.add_parser("status", help="Show local preference status and optional live SHRINCS check.")
    ps.add_argument("--check-live", action="store_true")
    ps.add_argument("--status-url", default=DEFAULT_STATUS_URL)
    ps.set_defaults(func=cmd_status)

    pc = sub.add_parser("check", help="Evaluate T-30min window and weekly reserve gate.")
    pc.add_argument("--minutes-left", type=float, required=True)
    pc.add_argument("--window-remaining", type=float, required=True)
    pc.add_argument("--weekly-remaining", type=float, default=None)
    pc.add_argument("--check-live", action="store_true")
    pc.add_argument("--status-url", default=DEFAULT_STATUS_URL)
    pc.add_argument("--dry-run", action="store_true")
    pc.add_argument("--allow-protocol-drift", action="store_true")
    pc.add_argument("--format", choices=("json", "summary"), default="json")
    pc.set_defaults(func=cmd_check)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
