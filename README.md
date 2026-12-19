# tiered-agent-delegation

Cross-platform Agent Skill & Python 3-tier quota router that connects **Gemini App (Web & Mobile)** to your local **Windows / macOS / Linux** machine via **GemBridge + Tailscale Funnel**, letting you combine three model quota pools automatically without wasting paid API credits.

> 跨平台（Windows / macOS / Linux）Agent Skill 與三層額度路由腳本：透過 **GemBridge + Tailscale Funnel** 將 **Gemini App（網頁與手機）** 連線到本機電腦，由 Gemini App 擔任主架構師，並自動依序調度 Antigravity 訂閱額度與每月 Gemini API 預算來執行程式實作與測試。

## Architecture & Quota Routing

| Role | Provider / Tool | Model (Default) | Guardrail / Reserve |
| :--- | :--- | :--- | :--- |
| **Main Brain** | Gemini App (Web & Mobile) via GemBridge | Gemini App Subscription | Architecture, stage planning, test cases, diff review |
| **Tier 1** | Antigravity CLI (`agy`) | `gemini-helium-medium` | Runs while Weekly > 5% and 5h > 5% (5% IDE reserve) |
| **Tier 2** | Antigravity CLI (`agy`) | `claude-sonnet-5-5-medium` | Runs while Weekly > 5% and 5h > 5% (not `disabled`) |
| **Tier 3** | `pi` CLI (`scripts/pi_run.py`) | `gemini-helium` (API Key) | Local monthly ledger (`~/.agent-router/budget-YYYY-MM.json`): $8.50 warn + `minimal` thinking, $9.50 auto-cutoff (exit `42`), auto-resets on the 1st |

### Safety Guarantees

- **No unsafe auto-approve flags**: `agy` always runs with `--mode accept-edits --disable-slash-commands` (never `--dangerously-skip-permissions`).
- **Anti-recursion guard**: `AGENT_DELEGATED=1` and `PI_DELEGATED=1` block nested worker delegation (exit `43`).
- **Clean state separation**: Scripts live in `~/.agents/skills/tiered-agent-delegation/scripts/`, while monthly spend ledgers live in `~/.agent-router/budget-YYYY-MM.json` so updating or sharing the skill never overwrites or leaks spend history.
- **Zero external Python dependencies**: Uses Python 3 standard library only (`python3` / `python`).

## Installation

### Option 1: Install via Skills CLI

```bash
npx skills add Bycxen/tiered-agent-delegation
```

### Option 2: Manual Install (Windows / macOS / Linux)

Copy `skills/tiered-agent-delegation/` into your user-scope skills directory:

- **Windows**: `%USERPROFILE%\.agents\skills\tiered-agent-delegation\`
- **macOS / Linux**: `~/.agents/skills/tiered-agent-delegation/`

Then follow [`skills/tiered-agent-delegation/references/setup-guide.md`](skills/tiered-agent-delegation/references/setup-guide.md) to set up Tailscale Funnel, GemBridge, `agy`, and `pi`.

## Quick Usage

Check live quota across all 3 tiers:

```bash
python3 ~/.agents/skills/tiered-agent-delegation/scripts/agent_run.py --status
```

Dispatch a scoped implementation stage:

```bash
python3 ~/.agents/skills/tiered-agent-delegation/scripts/agent_run.py \
  --label "stage-1-core" \
  --workdir "/path/to/repo" \
  --prompt-file "/tmp/stage1.txt"
```

Calibrate the monthly `pi` API ledger if your API key is also used outside `pi`:

```bash
python3 ~/.agents/skills/tiered-agent-delegation/scripts/pi_run.py --set-spent 2.50
```

## License

[MIT](LICENSE)
