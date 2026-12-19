#!/usr/bin/env python3
"""Cross-platform 3-tier quota router (Windows / macOS / Linux).

Tier 1: Antigravity `agy` Gemini subscription pool (default: gemini-helium-medium)
Tier 2: Antigravity `agy` Claude subscription pool (default: claude-sonnet-5-5-medium)
Tier 3: Local `pi` CLI on monthly $10 Gemini API budget via sibling `pi_run.py`
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

QUOTA_ERR_RE = re.compile(r"RESOURCE_EXHAUSTED|quota|rate.?limit|\b429\b|limit reached|exhausted", re.I)


def get_month_info() -> tuple[str, str]:
    now = dt.datetime.now()
    month_key = now.strftime("%Y-%m")
    if now.month == 12:
        next_reset = f"{now.year + 1}-01-01"
    else:
        next_reset = f"{now.year}-{now.month + 1:02d}-01"
    return month_key, next_reset


def resolve_agy() -> str | None:
    found = shutil.which("agy")
    if found:
        return found
    candidates = [
        Path.home() / ".local" / "bin" / ("agy.exe" if sys.platform == "win32" else "agy"),
        Path.home() / "AppData" / "Local" / "agy" / "bin" / "agy.exe",
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    return None


def parse_pct(val: str) -> int:
    v = val.strip().lower()
    if v == "disabled":
        return -2
    m = re.match(r"^(\d+)%$", v)
    return int(m.group(1)) if m else -1


def format_pct(p: int) -> str:
    if p == -2:
        return "disabled"
    if p < 0:
        return "unknown"
    return f"{p}%"


def get_agy_quota(agy_bin: str | None) -> dict:
    info = {
        "available": False,
        "error": "",
        "geminiWeekly": -1,
        "geminiWeeklyAt": "",
        "gemini5h": -1,
        "gemini5hAt": "",
        "claudeWeekly": -1,
        "claudeWeeklyAt": "",
        "claude5h": -1,
        "claude5hAt": "",
    }
    if not agy_bin:
        info["error"] = "agy executable not found in PATH"
        return info
    try:
        proc = subprocess.run(
            [agy_bin, "usage"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
        if proc.returncode != 0:
            info["error"] = f"agy usage exited {proc.returncode}"
            return info
        for line in proc.stdout.splitlines():
            parts = line.split("\t")
            if len(parts) < 3:
                continue
            pool, kind, rem = parts[0].strip(), parts[1].strip(), parse_pct(parts[2])
            rst = parts[3].strip() if len(parts) >= 4 else ""
            if "gemini" in pool.lower():
                if "weekly" in kind.lower():
                    info["geminiWeekly"], info["geminiWeeklyAt"] = rem, rst
                elif "five hour" in kind.lower():
                    info["gemini5h"], info["gemini5hAt"] = rem, rst
            elif "claude" in pool.lower():
                if "weekly" in kind.lower():
                    info["claudeWeekly"], info["claudeWeeklyAt"] = rem, rst
                elif "five hour" in kind.lower():
                    info["claude5h"], info["claude5hAt"] = rem, rst
        info["available"] = True
    except Exception as exc:
        info["error"] = str(exc)
    return info


def pool_ready(weekly: int, five_h: int, reserve: int) -> bool:
    return weekly > reserve and five_h > reserve


def get_pi_budget(month_key: str) -> dict:
    primary = Path.home() / ".agent-router" / f"budget-{month_key}.json"
    legacy = Path.home() / ".pi" / "agent" / f"budget-{month_key}.json"
    path = primary if primary.exists() else legacy
    if not path.exists():
        return {"spent": 0.0, "limit": 10.0, "hard": 9.5, "disabled": False, "reason": ""}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {
        "spent": float(data.get("spentUsd", 0.0)),
        "limit": float(data.get("monthlyLimit", 10.0)),
        "hard": float(data.get("hardLimit", 9.5)),
        "disabled": bool(data.get("disabled", False)),
        "reason": str(data.get("disableReason", "")),
    }


def build_plan(q: dict, pi_b: dict, reserve: int, force_tier: str) -> list[str]:
    if force_tier != "auto":
        return [force_tier]
    plan: list[str] = []
    if q["available"]:
        if pool_ready(q["geminiWeekly"], q["gemini5h"], reserve):
            plan.append("agy-gemini")
        if pool_ready(q["claudeWeekly"], q["claude5h"], reserve):
            plan.append("agy-claude")
    if (not pi_b["disabled"]) and pi_b["spent"] < pi_b["hard"]:
        plan.append("pi")
    return plan


def print_status(q: dict, pi_b: dict, reserve: int, plan: list[str], gemini_model: str, claude_model: str, next_reset: str) -> None:
    g_ready = q["available"] and pool_ready(q["geminiWeekly"], q["gemini5h"], reserve)
    c_ready = q["available"] and pool_ready(q["claudeWeekly"], q["claude5h"], reserve)
    p_ready = (not pi_b["disabled"]) and pi_b["spent"] < pi_b["hard"]
    next_tier = plan[0] if plan else "NONE_ALL_EXHAUSTED"

    print(f"[agent-router] reserve_floor={reserve}% next_tier={next_tier}")
    if not q["available"] and q["error"]:
        print(f"  (agy status note: {q['error']})")
    print(
        f"  Tier 1 (agy-gemini / {gemini_model}): weekly={format_pct(q['geminiWeekly'])} "
        f"(reset {q['geminiWeeklyAt']}), 5h={format_pct(q['gemini5h'])} (reset {q['gemini5hAt']}) => {'READY' if g_ready else 'SKIP'}"
    )
    print(
        f"  Tier 2 (agy-claude / {claude_model}): weekly={format_pct(q['claudeWeekly'])} "
        f"(reset {q['claudeWeeklyAt']}), 5h={format_pct(q['claude5h'])} (reset {q['claude5hAt']}) => {'READY' if c_ready else 'SKIP'}"
    )
    print(
        f"  Tier 3 (pi-api / gemini-helium): spent=${pi_b['spent']:.4f}/${pi_b['limit']:.2f} "
        f"(hard ${pi_b['hard']:.2f}, reset {next_reset}) => {'READY' if p_ready else 'DISABLED'}"
    )


def invoke_agy(agy_bin: str, model: str, prompt: str, workdir: str, timeout_sec: int) -> tuple[int, str, bool]:
    # Safety: NEVER use --dangerously-skip-permissions.
    cmd = [
        agy_bin,
        "-p",
        "--mode",
        "accept-edits",
        "--disable-slash-commands",
        "--output-format",
        "json",
        "--model",
        model,
        "--print-timeout",
        f"{timeout_sec}s",
        prompt,
    ]
    env = os.environ.copy()
    env["AGENT_DELEGATED"] = "1"
    proc = subprocess.run(
        cmd,
        cwd=workdir or None,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    quota_err = proc.returncode != 0 and bool(QUOTA_ERR_RE.search(proc.stdout))
    return proc.returncode, proc.stdout, quota_err


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="3-tier quota router (agy-gemini -> agy-claude -> pi)")
    p.add_argument("--prompt", default="", help="Task prompt text")
    p.add_argument("--prompt-file", default="", help="Read task prompt from UTF-8 file")
    p.add_argument("--force-tier", default="auto", choices=["auto", "agy-gemini", "agy-claude", "pi"])
    p.add_argument("--gemini-model", default="gemini-helium-medium")
    p.add_argument("--claude-model", default="claude-sonnet-5-5-medium")
    p.add_argument("--min-reserve-pct", type=int, default=5)
    p.add_argument("--allow-shell", action="store_true", help="Passed to Tier 3 pi_run.py")
    p.add_argument("--thinking", default="", choices=["", "off", "minimal", "low", "medium", "high", "xhigh"])
    p.add_argument("--workdir", default="", help="Working directory")
    p.add_argument("--label", default="delegated-task", help="Stage label")
    p.add_argument("--timeout-sec", type=int, default=300)
    p.add_argument("--status", action="store_true", help="Print 3-tier quota status and exit")
    return p.parse_args()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    args = parse_args()

    if os.environ.get("AGENT_DELEGATED") == "1" and not args.status:
        print("[agent-router] RECURSION BLOCKED: Nested agent delegation is forbidden.", file=sys.stderr)
        return 43

    month_key, next_reset = get_month_info()
    agy_bin = resolve_agy()
    quota = get_agy_quota(agy_bin)
    pi_b = get_pi_budget(month_key)
    plan = build_plan(quota, pi_b, args.min_reserve_pct, args.force_tier)

    if args.status:
        print_status(quota, pi_b, args.min_reserve_pct, plan, args.gemini_model, args.claude_model, next_reset)
        return 0

    prompt = args.prompt
    if args.prompt_file:
        prompt = Path(args.prompt_file).read_text(encoding="utf-8")
    if not prompt.strip():
        print("Error: Provide --prompt or --prompt-file (or use --status).", file=sys.stderr)
        return 2

    if not plan:
        print("[agent-router] BLOCKED: All 3 tiers (agy-gemini, agy-claude, pi-api) are exhausted or below reserve floor.")
        print_status(quota, pi_b, args.min_reserve_pct, plan, args.gemini_model, args.claude_model, next_reset)
        return 42

    pi_script = Path(__file__).resolve().parent / "pi_run.py"

    for tier in plan:
        if tier in ("agy-gemini", "agy-claude"):
            if not agy_bin:
                print(f"[agent-router] {tier} unavailable (agy not found); falling back...")
                continue
            model = args.gemini_model if tier == "agy-gemini" else args.claude_model
            print(f"[agent-router] Dispatching to {tier} (model={model}, label={args.label})")
            code, out, quota_err = invoke_agy(agy_bin, model, prompt, args.workdir, args.timeout_sec)
            if quota_err:
                print(f"[agent-router] {tier} hit quota/rate-limit at runtime; falling back to next tier...")
                continue
            print(out)
            print(f"[agent-router] completed tier={tier} model={model} exit={code}")
            return code
        elif tier == "pi":
            print(f"[agent-router] Dispatching to pi-api (label={args.label})")
            pi_cmd = [sys.executable, str(pi_script), "--label", args.label, "--prompt", prompt]
            if args.allow_shell:
                pi_cmd.append("--allow-shell")
            if args.thinking:
                pi_cmd.extend(["--thinking", args.thinking])
            if args.workdir:
                pi_cmd.extend(["--workdir", args.workdir])
            proc = subprocess.run(pi_cmd)
            return proc.returncode

    print("[agent-router] BLOCKED: All attempted tiers hit quota limits.")
    print_status(quota, pi_b, args.min_reserve_pct, [], args.gemini_model, args.claude_model, next_reset)
    return 42


if __name__ == "__main__":
    raise SystemExit(main())
