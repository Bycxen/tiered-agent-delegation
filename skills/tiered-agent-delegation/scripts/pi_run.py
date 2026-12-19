#!/usr/bin/env python3
"""Cross-platform monthly budget wrapper for `pi` CLI (Windows / macOS / Linux).

Tracks per-call token usage and USD cost from `pi -p --mode json` into
`~/.agent-router/budget-YYYY-MM.json` (auto-resets on the 1st of each month),
warns and downgrades thinking to `minimal` at $8.50, and auto-disables `pi`
at $9.50 or on API quota exhaustion (exit code 42).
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

MONTHLY_LIMIT_USD = 10.00
SOFT_LIMIT_USD = 8.50
HARD_LIMIT_USD = 9.50

QUOTA_RE = re.compile(r"RESOURCE_EXHAUSTED|quota.*exceeded|billing.*limit|\b429\b", re.I)


def get_month_info() -> tuple[str, str]:
    now = dt.datetime.now()
    month_key = now.strftime("%Y-%m")
    if now.month == 12:
        next_reset = f"{now.year + 1}-01-01"
    else:
        next_reset = f"{now.year}-{now.month + 1:02d}-01"
    return month_key, next_reset


def get_ledger_path(month_key: str) -> Path:
    state_dir = Path.home() / ".agent-router"
    state_dir.mkdir(parents=True, exist_ok=True)
    target = state_dir / f"budget-{month_key}.json"
    legacy = Path.home() / ".pi" / "agent" / f"budget-{month_key}.json"
    if not target.exists() and legacy.exists():
        shutil.copy2(legacy, target)
    return target


def new_ledger(month_key: str) -> dict:
    return {
        "month": month_key,
        "monthlyLimit": MONTHLY_LIMIT_USD,
        "softLimit": SOFT_LIMIT_USD,
        "hardLimit": HARD_LIMIT_USD,
        "spentUsd": 0.0,
        "totalTokens": 0,
        "calls": 0,
        "disabled": False,
        "disableReason": "",
        "updatedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
        "history": [],
    }


def load_ledger(path: Path, month_key: str) -> dict:
    if not path.exists():
        return new_ledger(month_key)
    data = json.loads(path.read_text(encoding="utf-8"))
    base = new_ledger(month_key)
    base.update(data)
    if not isinstance(base.get("history"), list):
        base["history"] = []
    return base


def save_ledger(path: Path, ledger: dict) -> None:
    ledger["updatedAt"] = dt.datetime.now(dt.timezone.utc).isoformat()
    path.write_text(json.dumps(ledger, indent=2, ensure_ascii=False), encoding="utf-8")


def format_summary(ledger: dict, next_reset: str) -> str:
    spent = float(ledger["spentUsd"])
    limit = float(ledger["monthlyLimit"])
    rem = max(0.0, limit - spent)
    if ledger["disabled"]:
        state = f"DISABLED ({ledger['disableReason']}; auto-resets {next_reset})"
    elif spent >= float(ledger["softLimit"]):
        state = "WARN_SOFT_LIMIT"
    else:
        state = "OK"
    return (
        f"[pi-budget] month={ledger['month']} spent=${spent:.4f}/${limit:.2f} "
        f"remaining=${rem:.4f} calls={ledger['calls']} status={state}"
    )


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Monthly-budget wrapper for pi CLI")
    p.add_argument("--prompt", default="", help="Task prompt text")
    p.add_argument("--prompt-file", default="", help="Read task prompt from UTF-8 file")
    p.add_argument("--allow-shell", action="store_true", help="Enable shell tool (powershell on Windows, bash on Unix)")
    p.add_argument("--thinking", default="", choices=["", "off", "minimal", "low", "medium", "high", "xhigh"])
    p.add_argument("--model", default="", help="Override pi model ID")
    p.add_argument("--workdir", default="", help="Working directory for pi")
    p.add_argument("--label", default="delegated-task", help="Short stage label for ledger")
    p.add_argument("--status", action="store_true", help="Print budget summary and exit")
    p.add_argument("--set-spent", type=float, default=-1.0, help="Manually calibrate spent USD")
    p.add_argument("--enable", action="store_true", help="Manually re-enable pi for current month")
    p.add_argument("--disable", action="store_true", help="Manually disable pi for current month")
    return p.parse_args()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    args = parse_args()

    if os.environ.get("PI_DELEGATED") == "1" and not args.status:
        print("[pi-budget] RECURSION BLOCKED: Nested pi delegation is forbidden.", file=sys.stderr)
        return 43

    month_key, next_reset = get_month_info()
    ledger_path = get_ledger_path(month_key)
    ledger = load_ledger(ledger_path, month_key)

    if args.set_spent >= 0:
        ledger["spentUsd"] = round(args.set_spent, 6)
        if ledger["spentUsd"] >= float(ledger["hardLimit"]):
            ledger["disabled"] = True
            ledger["disableReason"] = "hard_limit_reached"
        save_ledger(ledger_path, ledger)
        print(format_summary(ledger, next_reset))
        return 0

    if args.enable:
        ledger["disabled"] = False
        ledger["disableReason"] = ""
        save_ledger(ledger_path, ledger)
        print(format_summary(ledger, next_reset))
        return 0

    if args.disable:
        ledger["disabled"] = True
        ledger["disableReason"] = "manual_disable"
        save_ledger(ledger_path, ledger)
        print(format_summary(ledger, next_reset))
        return 0

    if args.status:
        print(format_summary(ledger, next_reset))
        return 0

    if ledger["disabled"] or float(ledger["spentUsd"]) >= float(ledger["hardLimit"]):
        if not ledger["disabled"]:
            ledger["disabled"] = True
            ledger["disableReason"] = "hard_limit_reached"
            save_ledger(ledger_path, ledger)
        print("[pi-budget] BLOCKED: Monthly Gemini API budget exhausted or near limit.")
        print(format_summary(ledger, next_reset))
        print(f"[pi-budget] ACTION: Pi agent is auto-disabled until {next_reset}.")
        return 42

    prompt = args.prompt
    if args.prompt_file:
        prompt = Path(args.prompt_file).read_text(encoding="utf-8")
    if not prompt.strip():
        print("Error: Provide --prompt or --prompt-file (or use --status).", file=sys.stderr)
        return 2

    pi_bin = shutil.which("pi")
    if not pi_bin:
        print("[pi-error] `pi` CLI not found in PATH.", file=sys.stderr)
        return 127

    effective_thinking = args.thinking
    soft_warn = float(ledger["spentUsd"]) >= float(ledger["softLimit"])
    if soft_warn and not effective_thinking:
        effective_thinking = "minimal"

    if args.allow_shell:
        shell_tool = "powershell" if sys.platform == "win32" else "bash"
        tools = f"read,edit,write,{shell_tool},grep,find,ls"
    else:
        tools = "read,edit,write,grep,find,ls"

    cmd = [pi_bin, "-p", "--mode", "json", "--no-session", "--no-skills", "--no-mcp", "--tools", tools]
    if args.model:
        cmd.extend(["--model", args.model])
    if effective_thinking:
        cmd.extend(["--thinking", effective_thinking])
    cmd.extend(["--", prompt])

    env = os.environ.copy()
    env["PI_DELEGATED"] = "1"
    env["AGENT_DELEGATED"] = "1"

    proc = subprocess.run(
        cmd,
        cwd=args.workdir or None,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    run_cost = 0.0
    run_tokens = 0
    used_model = ""
    last_text = ""
    error_lines: list[str] = []
    quota_hit = False
    agent_end_msgs = None

    for line in proc.stdout.splitlines():
        if QUOTA_RE.search(line):
            quota_hit = True
        stripped = line.lstrip()
        if stripped.startswith("{"):
            try:
                ev = json.loads(stripped)
            except json.JSONDecodeError:
                if proc.returncode != 0:
                    error_lines.append(line)
                continue
            ev_type = ev.get("type")
            if ev_type == "agent_end" and isinstance(ev.get("messages"), list):
                agent_end_msgs = ev["messages"]
            elif ev_type == "turn_end":
                msg = ev.get("message") or {}
                if msg.get("role") == "assistant":
                    if msg.get("model"):
                        used_model = str(msg["model"])
                    usage = msg.get("usage") or {}
                    cost_obj = usage.get("cost") or {}
                    if cost_obj.get("total") is not None:
                        run_cost += float(cost_obj["total"])
                    if usage.get("totalTokens") is not None:
                        run_tokens += int(usage["totalTokens"])
                    texts = [c.get("text", "") for c in (msg.get("content") or []) if c.get("type") == "text" and c.get("text")]
                    if texts:
                        last_text = "\n".join(texts)
            elif ev_type == "error" and ev.get("error"):
                error_lines.append(str(ev["error"]))
        elif proc.returncode != 0:
            error_lines.append(line)

    if agent_end_msgs is not None:
        end_cost = 0.0
        end_tokens = 0
        for msg in agent_end_msgs:
            if msg.get("role") == "assistant":
                if msg.get("model"):
                    used_model = str(msg["model"])
                usage = msg.get("usage") or {}
                cost_obj = usage.get("cost") or {}
                if cost_obj.get("total") is not None:
                    end_cost += float(cost_obj["total"])
                if usage.get("totalTokens") is not None:
                    end_tokens += int(usage["totalTokens"])
                texts = [c.get("text", "") for c in (msg.get("content") or []) if c.get("type") == "text" and c.get("text")]
                if texts:
                    last_text = "\n".join(texts)
        if end_cost > 0 or end_tokens > 0:
            run_cost = end_cost
            run_tokens = end_tokens

    ledger["spentUsd"] = round(float(ledger["spentUsd"]) + run_cost, 6)
    ledger["totalTokens"] = int(ledger["totalTokens"]) + run_tokens
    ledger["calls"] = int(ledger["calls"]) + 1
    ledger["history"].append(
        {
            "ts": dt.datetime.now(dt.timezone.utc).isoformat(),
            "label": args.label,
            "model": used_model,
            "thinking": effective_thinking,
            "tokens": run_tokens,
            "costUsd": round(run_cost, 6),
            "exitCode": proc.returncode,
        }
    )
    ledger["history"] = ledger["history"][-200:]

    just_disabled = False
    if quota_hit and proc.returncode != 0:
        ledger["disabled"] = True
        ledger["disableReason"] = "api_quota_exhausted"
        just_disabled = True
    elif float(ledger["spentUsd"]) >= float(ledger["hardLimit"]):
        ledger["disabled"] = True
        ledger["disableReason"] = "hard_limit_reached"
        just_disabled = True

    save_ledger(ledger_path, ledger)

    if last_text.strip():
        print(last_text)
    if error_lines:
        print("[pi-error] " + "\n".join(error_lines).strip())
    print(f"\n[pi-run] model={used_model} tokens={run_tokens} cost=${run_cost:.5f} exit={proc.returncode}")
    if soft_warn and not ledger["disabled"]:
        print(f"[pi-budget] WARNING: Monthly spend reached soft limit (${float(ledger['softLimit']):.2f}). Auto-using minimal thinking.")
    print(format_summary(ledger, next_reset))

    if just_disabled:
        print(f"[pi-budget] AUTO-DISABLED: Hard limit or API quota reached. Pi is disabled until {next_reset}.")
        return 42

    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
