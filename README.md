# tiered-agent-delegation

Cross-platform Agent Skill & auto-detecting Python quota router that connects **Gemini App (Web & Mobile)** to your local **Windows / macOS / Linux** machine via **GemBridge + Tailscale Funnel**, letting you combine multiple subscriptions and API budgets automatically with optimal **Model × Harness** pairing.

> 跨平台（Windows / macOS / Linux）Agent Skill 與自動偵測路由腳本：透過 **GemBridge + Tailscale Funnel** 將 **Gemini App（網頁與手機）** 連線到本機電腦，自動偵測電腦上已安裝的 CLI 與訂閱（`agy`、`pi`、`claude`、Gemini API Key），推薦最佳的「大模型配輕 Harness / 小模型配重 Harness」分工並自動分流額度。

## Architecture & Auto-Detected Profiles

Run `--detect` once on any machine to automatically pick the best compliant profile and save it to `~/.agent-router/config.json`:

| Detected Profile | Heavy Tasks (Large Model + Lean Harness) | Routine Tasks (Small Model + Rich Harness) | Fallback |
| :--- | :--- | :--- | :--- |
| **`ultra-pi-heavy`** (Google AI Ultra in `pi` + `agy`) | `pi` (Ultra allowance) → `gemini-4-neon` | `agy` (Antigravity quota) → `gemini-helium-medium` | `agy` Claude → `pi-api` |
| **`pro-agy-with-claude-cli`** (Google AI Pro + `claude` CLI) | `claude` CLI (or `agy` Neon) | `agy` → `gemini-helium-medium` | `agy` Claude → `pi-api` |
| **`pro-agy-hybrid`** (Google AI Pro + `pi` API Key) | Gemini App (Main Brain) / `agy` Neon | `agy` → `gemini-helium-medium` | `agy` Claude → `pi-api` |
| **`api-only-or-free-agy`** (Free `agy` / API Key only) | `pi` + `GEMINI_API_KEY` → `gemini-4-neon` | `agy` free weekly / BYOK | Monthly hard cap (`$9.50`, exit `42`) |

### Safety & Compliance Guarantees

- **Official subscription compliance**: Google's third-party CLI subscription login in `pi` is officially available for **Google AI Ultra** (not Pro). Never reuse Antigravity OAuth tokens or unofficial proxies inside `pi`.
- **No unsafe auto-approve flags**: `agy` always uses `--mode accept-edits --disable-slash-commands`; `claude` always uses `--permission-mode acceptEdits` (never `--dangerously-skip-permissions`).
- **Anti-recursion guard**: `AGENT_DELEGATED=1` and `PI_DELEGATED=1` block nested worker delegation (exit `43`).
- **Clean state separation**: Scripts live in `~/.agents/skills/tiered-agent-delegation/scripts/`, while personal routing config (`~/.agent-router/config.json`) and monthly spend ledgers (`~/.agent-router/budget-YYYY-MM.json`) stay in `~/.agent-router/`.
- **Zero external Python dependencies**: Pure Python 3 standard library (`python3` / `python`).

## Installation (Two Halves)

Because Gemini App orchestrates your local machine over GemBridge, install both halves once:

### 1. Install Local Scripts (Windows / macOS / Linux)

```bash
npx skills add Bycxen/tiered-agent-delegation
```

*(Or manually copy `skills/tiered-agent-delegation/` to `~/.agents/skills/tiered-agent-delegation/`.)*

### 2. Teach Gemini App This Skill

In Gemini App (Web or Mobile), ask Gemini:

> *"Import `https://github.com/Bycxen/tiered-agent-delegation` as a custom skill."*

(Or paste `skills/tiered-agent-delegation/SKILL.md` into your Gemini Skills Manager.)
Then follow [`skills/tiered-agent-delegation/references/setup-guide.md`](skills/tiered-agent-delegation/references/setup-guide.md) to pair GemBridge over Tailscale Funnel.

## Quick Usage

Auto-detect your machine and generate `~/.agent-router/config.json`:

```bash
python3 ~/.agents/skills/tiered-agent-delegation/scripts/agent_run.py --detect
python3 ~/.agents/skills/tiered-agent-delegation/scripts/agent_run.py --init
```

Check live quota across all tiers:

```bash
python3 ~/.agents/skills/tiered-agent-delegation/scripts/agent_run.py --status
```

Dispatch a scoped implementation stage (`--task-size routine` or `--task-size heavy`):

```bash
python3 ~/.agents/skills/tiered-agent-delegation/scripts/agent_run.py \
  --task-size routine \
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
