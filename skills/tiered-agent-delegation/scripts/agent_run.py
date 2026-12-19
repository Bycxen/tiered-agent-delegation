#!/usr/bin/env python3
"""Cross-platform auto-detecting quota router (Windows / macOS / Linux).

Supports:
  - `--detect`: Inspect installed CLIs, subscriptions, and API keys; recommend the
    optimal compliant Model x Harness pairing.
  - `--init`: Write the recommended profile to `~/.agent-router/config.json`.
  - `--status`: Print live quota and routing order across all configured tiers.
  - Dispatch (`--prompt` / `--prompt-file`): Route `routine` (small model + richer
    harness) or `heavy` (large model + leaner harness) stages with automatic
    quota fallback and recursion guards.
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

CONFIG_PATH = Path.home() / ".agent-router" / "config.json"


def get_month_info() -> tuple[str, str]:
    now = dt.datetime.now()
    month_key = now.strftime("%Y-%m")
    if now.month == 12:
        next_reset = f"{now.year + 1}-01-01"
    else:
        next_reset = f"{now.year}-{now.month + 1:02d}-01"
    return month_key, next_reset


def resolve_bin(name: str, extra_candidates: list[Path] | None = None) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    for c in extra_candidates or []:
        if c.exists():
            return str(c)
    return None


def resolve_agy() -> str | None:
    exe = "agy.exe" if sys.platform == "win32" else "agy"
    return resolve_bin(
        "agy",
        [
            Path.home() / ".local" / "bin" / exe,
            Path.home() / "AppData" / "Local" / "agy" / "bin" / "agy.exe",
        ],
    )


def resolve_pi() -> str | None:
    return resolve_bin("pi")


def resolve_claude() -> str | None:
    exe = "claude.exe" if sys.platform == "win32" else "claude"
    return resolve_bin("claude", [Path.home() / ".local" / "bin" / exe])


def resolve_gembridge() -> str | None:
    exe = "gembridge.exe" if sys.platform == "win32" else "gembridge"
    return resolve_bin("gembridge", [Path.home() / ".local" / "bin" / exe])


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


def read_json_safe(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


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
        "byokMode": False,
    }
    agy_settings = read_json_safe(Path.home() / ".gemini" / "antigravity-cli" / "settings.json")
    if str(agy_settings.get("modelProvider", "")).lower() == "gemini":
        info["byokMode"] = True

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
    data = read_json_safe(path)
    return {
        "spent": float(data.get("spentUsd", 0.0)),
        "limit": float(data.get("monthlyLimit", 10.0)),
        "hard": float(data.get("hardLimit", 9.5)),
        "disabled": bool(data.get("disabled", False)),
        "reason": str(data.get("disableReason", "")),
    }


def detect_environment() -> dict:
    agy_bin = resolve_agy()
    pi_bin = resolve_pi()
    claude_bin = resolve_claude()
    gembridge_bin = resolve_gembridge()

    agy_q = get_agy_quota(agy_bin)
    pi_settings = read_json_safe(Path.home() / ".pi" / "agent" / "settings.json")
    pi_auth = read_json_safe(Path.home() / ".pi" / "agent" / "auth.json")
    auth_keys = [k.lower() for k in pi_auth.keys()]

    pi_has_ultra = any("ultra" in k for k in auth_keys) or ("ultra" in str(pi_settings.get("defaultProvider", "")).lower())
    has_gemini_api_key = bool(os.environ.get("GEMINI_API_KEY")) or ("google" in auth_keys)
    agy_has_claude_pool = agy_q["claudeWeekly"] >= 0 or agy_q["claude5h"] >= 0 or agy_q["claude5h"] == -2
    agy_has_paid = agy_q["available"] and (agy_has_claude_pool or agy_q["gemini5h"] >= 0)

    if pi_bin and pi_has_ultra:
        profile = "ultra-pi-heavy"
        rationale = (
            "Google AI Ultra detected in `pi`: run large models (gemini-4-neon) on `pi` "
            "(lean harness, saves tokens, separate monthly Ultra allowance) and smaller models "
            "(gemini-helium-medium) on `agy` (richer harness, separate Antigravity quota)."
        )
        routine_order = ["agy-gemini", "pi-ultra", "agy-claude", "pi-api"]
        heavy_order = ["pi-ultra", "agy-gemini", "agy-claude", "pi-api"]
        models = {
            "agyGeminiRoutine": "gemini-helium-medium",
            "agyGeminiHeavy": "gemini-4-neon-medium",
            "agyClaude": "claude-sonnet-5-5-medium",
            "piUltraHeavy": "gemini-4-neon",
            "piApiRoutine": "gemini-helium",
            "piApiHeavy": "gemini-4-neon",
        }
    elif agy_has_paid and claude_bin:
        profile = "pro-agy-with-claude-cli"
        rationale = (
            "Antigravity paid subscription + Claude Code detected: keep Gemini App as main brain, "
            "use `agy` subscription (richer harness) for routine `gemini-helium-medium` stages, "
            "use `claude` CLI (or `agy` Neon) for heavy stages, and keep `pi` + Gemini API key "
            "as the metered fallback (note: official `pi` Google subscription requires Ultra, not Pro)."
        )
        routine_order = ["agy-gemini", "agy-claude", "pi-api", "claude-cli"]
        heavy_order = ["claude-cli", "agy-gemini", "agy-claude", "pi-api"]
        models = {
            "agyGeminiRoutine": "gemini-helium-medium",
            "agyGeminiHeavy": "gemini-4-neon-medium",
            "agyClaude": "claude-sonnet-5-5-medium",
            "piApiRoutine": "gemini-helium",
            "piApiHeavy": "gemini-4-neon",
        }
    elif agy_has_paid:
        profile = "pro-agy-hybrid"
        rationale = (
            "Antigravity paid subscription + `pi` API key detected: official `pi` subscription "
            "auth requires Google AI Ultra, so keep Gemini App as main brain, route routine small-model "
            "stages to `agy` (`gemini-helium-medium`, rich harness + shared pool stretches quota), "
            "then `agy` Claude pool, then metered `pi` (`gemini-helium` / `gemini-4-neon` on API key)."
        )
        routine_order = ["agy-gemini", "agy-claude", "pi-api"]
        heavy_order = ["agy-gemini", "agy-claude", "pi-api"]
        models = {
            "agyGeminiRoutine": "gemini-helium-medium",
            "agyGeminiHeavy": "gemini-4-neon-medium",
            "agyClaude": "claude-sonnet-5-5-medium",
            "piApiRoutine": "gemini-helium",
            "piApiHeavy": "gemini-4-neon",
        }
    else:
        profile = "api-only-or-free-agy"
        rationale = (
            "No paid Antigravity pool detected: use `agy` free weekly pool (or `agy` BYOK with "
            "GEMINI_API_KEY) for small-model tasks needing richer harness, and `pi` + GEMINI_API_KEY "
            "with hard monthly budget guardrails for lean-harness tasks."
        )
        routine_order = ["agy-gemini", "pi-api"] if agy_bin else ["pi-api"]
        heavy_order = ["pi-api"]
        models = {
            "agyGeminiRoutine": "gemini-4-hydrogen-medium",
            "agyGeminiHeavy": "gemini-4-hydrogen-high",
            "agyClaude": "claude-sonnet-5-5-medium",
            "piApiRoutine": "gemini-helium",
            "piApiHeavy": "gemini-4-neon",
        }

    return {
        "detected": {
            "platform": sys.platform,
            "gembridge": bool(gembridge_bin),
            "agy": bool(agy_bin),
            "agyPaidPool": agy_has_paid,
            "agyByokMode": agy_q["byokMode"],
            "pi": bool(pi_bin),
            "piUltraAuth": pi_has_ultra,
            "piDefaultModel": pi_settings.get("defaultModel", ""),
            "geminiApiKey": has_gemini_api_key,
            "claudeCli": bool(claude_bin),
        },
        "recommended": {
            "profile": profile,
            "minReservePct": 5,
            "routineOrder": routine_order,
            "heavyOrder": heavy_order,
            "models": models,
            "rationale": rationale,
        },
        "agyQuota": agy_q,
    }


def load_config() -> dict:
    cfg = read_json_safe(CONFIG_PATH)
    if cfg:
        return cfg
    return {
        "profile": "default-3tier",
        "minReservePct": 5,
        "routineOrder": ["agy-gemini", "agy-claude", "pi-api"],
        "heavyOrder": ["agy-gemini", "agy-claude", "pi-api"],
        "models": {
            "agyGeminiRoutine": "gemini-helium-medium",
            "agyGeminiHeavy": "gemini-4-neon-medium",
            "agyClaude": "claude-sonnet-5-5-medium",
            "piUltraHeavy": "gemini-4-neon",
            "piApiRoutine": "gemini-helium",
            "piApiHeavy": "gemini-4-neon",
        },
    }


def save_config(rec: dict) -> Path:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "profile": rec["profile"],
        "minReservePct": rec["minReservePct"],
        "routineOrder": rec["routineOrder"],
        "heavyOrder": rec["heavyOrder"],
        "models": rec["models"],
        "updatedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    CONFIG_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return CONFIG_PATH


def normalize_tier(t: str) -> str:
    return "pi-api" if t == "pi" else t


def tier_available(tier: str, q: dict, pi_b: dict, reserve: int, agy_bin: str | None, pi_bin: str | None, claude_bin: str | None) -> bool:
    t = normalize_tier(tier)
    if t == "agy-gemini":
        return bool(agy_bin) and q["available"] and pool_ready(q["geminiWeekly"], q["gemini5h"], reserve)
    if t == "agy-claude":
        return bool(agy_bin) and q["available"] and pool_ready(q["claudeWeekly"], q["claude5h"], reserve)
    if t == "agy-api":
        return bool(agy_bin) and q["byokMode"] and bool(os.environ.get("GEMINI_API_KEY"))
    if t == "pi-ultra":
        return bool(pi_bin)
    if t == "pi-api":
        return bool(pi_bin) and (not pi_b["disabled"]) and pi_b["spent"] < pi_b["hard"]
    if t == "claude-cli":
        return bool(claude_bin)
    return False


def build_plan(cfg: dict, task_size: str, q: dict, pi_b: dict, reserve: int, force_tier: str, agy_bin: str | None, pi_bin: str | None, claude_bin: str | None) -> list[str]:
    if force_tier != "auto":
        return [normalize_tier(force_tier)]
    order = cfg.get("heavyOrder" if task_size == "heavy" else "routineOrder", ["agy-gemini", "agy-claude", "pi-api"])
    return [normalize_tier(t) for t in order if tier_available(t, q, pi_b, reserve, agy_bin, pi_bin, claude_bin)]


def print_detect(det: dict) -> None:
    d = det["detected"]
    r = det["recommended"]
    print(f"[agent-router] environment detection ({d['platform']})")
    print(
        f"  CLIs: gembridge={'YES' if d['gembridge'] else 'no'}, "
        f"agy={'YES' if d['agy'] else 'no'} (paid_pool={'YES' if d['agyPaidPool'] else 'no'}, byok={'YES' if d['agyByokMode'] else 'no'}), "
        f"pi={'YES' if d['pi'] else 'no'} (ultra_auth={'YES' if d['piUltraAuth'] else 'no'}, default={d['piDefaultModel'] or 'unset'}), "
        f"claude={'YES' if d['claudeCli'] else 'no'}, "
        f"GEMINI_API_KEY={'SET' if d['geminiApiKey'] else 'unset'}"
    )
    print(f"  Recommended Profile : {r['profile']}")
    print(f"  Routine Order (small model + rich harness) : {' -> '.join(r['routineOrder'])}")
    print(f"  Heavy Order   (large model + lean harness) : {' -> '.join(r['heavyOrder'])}")
    print(f"  Rationale: {r['rationale']}")
    print(f"  Next step: run with --init to save to {CONFIG_PATH}")


def print_status(cfg: dict, task_size: str, q: dict, pi_b: dict, reserve: int, plan: list[str], gemini_model: str, claude_model: str, next_reset: str) -> None:
    g_ready = q["available"] and pool_ready(q["geminiWeekly"], q["gemini5h"], reserve)
    c_ready = q["available"] and pool_ready(q["claudeWeekly"], q["claude5h"], reserve)
    p_ready = (not pi_b["disabled"]) and pi_b["spent"] < pi_b["hard"]
    next_tier = plan[0] if plan else "NONE_ALL_EXHAUSTED"

    print(
        f"[agent-router] profile={cfg.get('profile', 'default')} task_size={task_size} "
        f"reserve_floor={reserve}% next_tier={next_tier}"
    )
    if not q["available"] and q["error"]:
        print(f"  (agy status note: {q['error']})")
    print(
        f"  Tier agy-gemini ({gemini_model}): weekly={format_pct(q['geminiWeekly'])} "
        f"(reset {q['geminiWeeklyAt']}), 5h={format_pct(q['gemini5h'])} (reset {q['gemini5hAt']}) => {'READY' if g_ready else 'SKIP'}"
    )
    print(
        f"  Tier agy-claude ({claude_model}): weekly={format_pct(q['claudeWeekly'])} "
        f"(reset {q['claudeWeeklyAt']}), 5h={format_pct(q['claude5h'])} (reset {q['claude5hAt']}) => {'READY' if c_ready else 'SKIP'}"
    )
    print(
        f"  Tier pi-api ({cfg.get('models', {}).get('piApiRoutine', 'gemini-helium')}): "
        f"spent=${pi_b['spent']:.4f}/${pi_b['limit']:.2f} "
        f"(hard ${pi_b['hard']:.2f}, reset {next_reset}) => {'READY' if p_ready else 'DISABLED'}"
    )
    if resolve_claude():
        print("  Tier claude-cli: installed => READY (on-demand via config or --force-tier claude-cli)")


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


def invoke_claude_cli(claude_bin: str, prompt: str, workdir: str) -> tuple[int, str, bool]:
    # Safety: NEVER use --dangerously-skip-permissions.
    cmd = [claude_bin, "-p", "--permission-mode", "acceptEdits", prompt]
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


def invoke_pi_ultra(pi_bin: str, model: str, prompt: str, workdir: str, allow_shell: bool, thinking: str) -> tuple[int, str, bool]:
    if allow_shell:
        shell_tool = "powershell" if sys.platform == "win32" else "bash"
        tools = f"read,edit,write,{shell_tool},grep,find,ls"
    else:
        tools = "read,edit,write,grep,find,ls"
    cmd = [pi_bin, "-p", "--no-session", "--no-skills", "--no-mcp", "--tools", tools]
    if model:
        cmd.extend(["--model", model])
    if thinking:
        cmd.extend(["--thinking", thinking])
    cmd.extend(["--", prompt])
    env = os.environ.copy()
    env["AGENT_DELEGATED"] = "1"
    env["PI_DELEGATED"] = "1"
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
    p = argparse.ArgumentParser(description="Cross-platform auto-detecting quota router")
    p.add_argument("--prompt", default="", help="Task prompt text")
    p.add_argument("--prompt-file", default="", help="Read task prompt from UTF-8 file")
    p.add_argument("--task-size", default="routine", choices=["routine", "heavy"], help="routine=small model+rich harness, heavy=large model+lean harness")
    p.add_argument("--force-tier", default="auto", choices=["auto", "agy-gemini", "agy-claude", "agy-api", "pi-ultra", "pi", "pi-api", "claude-cli"])
    p.add_argument("--gemini-model", default="", help="Override agy Gemini model ID")
    p.add_argument("--claude-model", default="", help="Override agy Claude model ID")
    p.add_argument("--min-reserve-pct", type=int, default=-1, help="Override reserve floor pct (default 5 or config)")
    p.add_argument("--allow-shell", action="store_true", help="Enable shell tool in pi")
    p.add_argument("--thinking", default="", choices=["", "off", "minimal", "low", "medium", "high", "xhigh"])
    p.add_argument("--workdir", default="", help="Working directory")
    p.add_argument("--label", default="delegated-task", help="Stage label")
    p.add_argument("--timeout-sec", type=int, default=300)
    p.add_argument("--status", action="store_true", help="Print quota status and exit")
    p.add_argument("--detect", action="store_true", help="Detect local CLIs/subscriptions and recommend routing")
    p.add_argument("--init", action="store_true", help="Save recommended profile to ~/.agent-router/config.json")
    return p.parse_args()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    args = parse_args()

    if args.detect or args.init:
        det = detect_environment()
        print_detect(det)
        if args.init:
            saved = save_config(det["recommended"])
            print(f"[agent-router] Saved personalized config to {saved}")
        return 0

    if os.environ.get("AGENT_DELEGATED") == "1" and not args.status:
        print("[agent-router] RECURSION BLOCKED: Nested agent delegation is forbidden.", file=sys.stderr)
        return 43

    cfg = load_config()
    models = cfg.get("models", {})
    reserve = args.min_reserve_pct if args.min_reserve_pct >= 0 else int(cfg.get("minReservePct", 5))
    gemini_model = args.gemini_model or (
        models.get("agyGeminiHeavy", "gemini-4-neon-medium")
        if args.task_size == "heavy"
        else models.get("agyGeminiRoutine", "gemini-helium-medium")
    )
    claude_model = args.claude_model or models.get("agyClaude", "claude-sonnet-5-5-medium")

    month_key, next_reset = get_month_info()
    agy_bin = resolve_agy()
    pi_bin = resolve_pi()
    claude_bin = resolve_claude()
    quota = get_agy_quota(agy_bin)
    pi_b = get_pi_budget(month_key)
    plan = build_plan(cfg, args.task_size, quota, pi_b, reserve, args.force_tier, agy_bin, pi_bin, claude_bin)

    if args.status:
        print_status(cfg, args.task_size, quota, pi_b, reserve, plan, gemini_model, claude_model, next_reset)
        return 0

    prompt = args.prompt
    if args.prompt_file:
        prompt = Path(args.prompt_file).read_text(encoding="utf-8")
    if not prompt.strip():
        print("Error: Provide --prompt or --prompt-file (or use --status / --detect / --init).", file=sys.stderr)
        return 2

    if not plan:
        print("[agent-router] BLOCKED: All configured tiers are exhausted or below reserve floor.")
        print_status(cfg, args.task_size, quota, pi_b, reserve, plan, gemini_model, claude_model, next_reset)
        return 42

    pi_script = Path(__file__).resolve().parent / "pi_run.py"

    for tier in plan:
        if tier in ("agy-gemini", "agy-claude", "agy-api"):
            if not agy_bin:
                print(f"[agent-router] {tier} unavailable (agy not found); falling back...")
                continue
            model = claude_model if tier == "agy-claude" else gemini_model
            print(f"[agent-router] Dispatching to {tier} (model={model}, task_size={args.task_size}, label={args.label})")
            code, out, quota_err = invoke_agy(agy_bin, model, prompt, args.workdir, args.timeout_sec)
            if quota_err:
                print(f"[agent-router] {tier} hit quota/rate-limit at runtime; falling back to next tier...")
                continue
            print(out)
            print(f"[agent-router] completed tier={tier} model={model} exit={code}")
            return code
        elif tier == "pi-ultra":
            if not pi_bin:
                print("[agent-router] pi-ultra unavailable (pi not found); falling back...")
                continue
            u_model = models.get("piUltraHeavy", "gemini-4-neon")
            print(f"[agent-router] Dispatching to pi-ultra (model={u_model}, label={args.label})")
            code, out, quota_err = invoke_pi_ultra(pi_bin, u_model, prompt, args.workdir, args.allow_shell, args.thinking)
            if quota_err:
                print("[agent-router] pi-ultra hit quota/rate-limit; falling back to next tier...")
                continue
            print(out)
            print(f"[agent-router] completed tier=pi-ultra model={u_model} exit={code}")
            return code
        elif tier == "claude-cli":
            if not claude_bin:
                print("[agent-router] claude-cli unavailable; falling back...")
                continue
            print(f"[agent-router] Dispatching to claude-cli (label={args.label})")
            code, out, quota_err = invoke_claude_cli(claude_bin, prompt, args.workdir)
            if quota_err:
                print("[agent-router] claude-cli hit quota/rate-limit; falling back to next tier...")
                continue
            print(out)
            print(f"[agent-router] completed tier=claude-cli exit={code}")
            return code
        elif tier == "pi-api":
            pi_model = models.get("piApiHeavy", "gemini-4-neon") if args.task_size == "heavy" else models.get("piApiRoutine", "gemini-helium")
            print(f"[agent-router] Dispatching to pi-api (model={pi_model}, label={args.label})")
            pi_cmd = [sys.executable, str(pi_script), "--label", args.label, "--model", pi_model, "--prompt", prompt]
            if args.allow_shell:
                pi_cmd.append("--allow-shell")
            if args.thinking:
                pi_cmd.extend(["--thinking", args.thinking])
            if args.workdir:
                pi_cmd.extend(["--workdir", args.workdir])
            proc = subprocess.run(pi_cmd)
            return proc.returncode

    print("[agent-router] BLOCKED: All attempted tiers hit quota limits.")
    print_status(cfg, args.task_size, quota, pi_b, reserve, [], gemini_model, claude_model, next_reset)
    return 42


if __name__ == "__main__":
    raise SystemExit(main())
