# Setup Guide: Gemini App + GemBridge + Auto-Detecting Quota Router (Windows / macOS / Linux)

Complete zero-to-one guide to connect Gemini App (Web and Mobile) to a local machine over a permanent HTTPS MCP endpoint, auto-detect installed coding CLIs and subscriptions, and route tasks across the optimal **Model x Harness** combination.

## Step 1: Prerequisites

Install Python 3.11+, `uv`, `git`, and optional `ripgrep` (`rg`):

- **Windows (PowerShell)**:
  ```powershell
  winget install --id astral-sh.uv -e
  winget install --id Git.Git -e
  winget install --id BurntSushi.ripgrep.MSVC -e
  ```
- **macOS (Homebrew)**:
  ```bash
  brew install uv git ripgrep
  ```
- **Linux (Debian/Ubuntu)**:
  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh
  sudo apt-get update && sudo apt-get install -y git ripgrep
  ```

## Step 2: Install Tailscale and Enable Funnel (Permanent HTTPS URL)

1. Install Tailscale:
   - **Windows**: `winget install --id Tailscale.Tailscale -e`
   - **macOS**: `brew install --cask tailscale`
   - **Linux**: `curl -fsSL https://tailscale.com/install.sh | sh && sudo tailscale up`
2. Sign in to Tailscale and verify `tailscale status`.
3. Open `https://login.tailscale.com/admin/dns` and enable **MagicDNS** and **HTTPS Certificates**.
4. Expose GemBridge's local port (`8787`) over Funnel (first run prints a one-time activation URL; open it and click **Enable Funnel**):
   ```bash
   tailscale funnel --bg 8787
   ```

## Step 3: Install GemBridge and Register Background Service

Install GemBridge persistently (not via ephemeral `uvx`) so OS background services work:

```bash
uv tool install gembridge
gembridge up --workspace "/path/to/your/workspace" --tunnel auto
```

Verify the printed `MCP Endpoint` is your permanent `https://<host>.<tailnet>.ts.net/mcp` URL, then register the OS background service:

```bash
gembridge service install
gembridge service status
```

- **Windows note**: If `gembridge service status` shows `Ready` instead of `Running`, start it once manually:
  ```powershell
  Start-ScheduledTask -TaskName "LAGK-Task-Gateway"
  ```
- **Verify end-to-end health**:
  ```bash
  gembridge doctor --live
  ```

## Step 4: Connect GemBridge & Import This Skill in Gemini App

1. Generate a 2-minute one-time pairing code (never paste your master token into a browser form):
   ```bash
   gembridge pair
   ```
2. Open `https://gemini.google.com/customize/connectors` -> click **+ Custom** -> paste `https://<host>.<tailnet>.ts.net/mcp` -> sign in with the pairing code.
3. Optional: Open the connector -> **Available actions** -> set **Read only** to **Always allow**.
4. **Teach Gemini App this workflow (Import Skill)**:
   - In a Gemini App chat, ask Gemini to import this GitHub repository as a custom skill (e.g., *"Import `https://github.com/Bycxen/tiered-agent-delegation` as a skill"*), or copy `SKILL.md` into your Gemini Skills Manager.
   - Once saved, Gemini App (both Web and Mobile) will automatically follow the detection, quota-checking, and phased delegation workflow whenever you mention `@Gembridge` and ask to delegate coding or check quotas.

## Step 5: Install Local Worker CLIs (User Scope)

Install whichever CLIs match your subscriptions:

1. **Antigravity CLI (`agy`)**:
   - Place the binary in user scope (`%USERPROFILE%\.local\bin\agy.exe` on Windows, `~/.local/bin/agy` on macOS/Linux) and ensure it is in `PATH`.
   - For subscription mode: run `agy login` and verify `agy usage`.
   - For BYOK Gemini API key mode (optional): set `"modelProvider": "gemini"` in `~/.gemini/antigravity-cli/settings.json` and export `GEMINI_API_KEY`.
2. **`pi` CLI**:
   - Install globally: `npm install -g @earendil-works/pi-coding-agent`
   - **Google AI Ultra subscribers**: Select the official **Google AI Ultra plan** provider inside `pi` settings (independent monthly allowance, does not consume Antigravity quota).
   - **Google AI Pro / API key users**: Configure `GEMINI_API_KEY` (do **not** reuse Antigravity OAuth tokens in `pi`), run `pi update --models`, and set `"defaultProvider": "google"`, `"defaultModel": "gemini-helium"` in `~/.pi/agent/settings.json`.
3. **Claude Code (`claude`, optional)**:
   - If you also hold a Claude Pro/Max subscription, install `claude` CLI and sign in; `--detect` will automatically include it for heavy-model delegation.

## Step 6: Install Local Skill Files & Run Auto-Detection

Install the local skill files into `~/.agents/skills/tiered-agent-delegation/`:

```bash
npx skills add Bycxen/tiered-agent-delegation
```

Then run auto-detection to inspect your machine and generate your personalized `~/.agent-router/config.json`:

```bash
python3 ~/.agents/skills/tiered-agent-delegation/scripts/agent_run.py --detect
python3 ~/.agents/skills/tiered-agent-delegation/scripts/agent_run.py --init
python3 ~/.agents/skills/tiered-agent-delegation/scripts/agent_run.py --status
```
