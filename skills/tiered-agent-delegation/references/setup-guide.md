# Setup Guide: Gemini App + GemBridge + 3-Tier Quota Router (Windows / macOS / Linux)

Complete zero-to-one guide to connect Gemini App (Web and Mobile) to a local machine over a permanent HTTPS MCP endpoint, combining three quota pools:

1. **Main Brain**: Gemini App subscription (architecture, planning, test cases, diff review).
2. **Tier 1 and Tier 2**: Antigravity subscription via `agy` CLI (Gemini pool, then Claude pool, keeping a 5% IDE reserve).
3. **Tier 3**: Gemini API key monthly credit via `pi` CLI (`gemini-helium`, local monthly ledger with auto-cutoff).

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

## Step 4: Connect GemBridge in Gemini App

1. Generate a 2-minute one-time pairing code (never paste your master token into a browser form):
   ```bash
   gembridge pair
   ```
2. Open `https://gemini.google.com/customize/connectors` -> click **+ Custom** -> paste `https://<host>.<tailnet>.ts.net/mcp` -> sign in with the pairing code.
3. Optional: Open the connector -> **Available actions** -> set **Read only** to **Always allow**.
4. Works on both **Gemini Web** and **Gemini Mobile App (Android / iOS)** as long as the local machine is online.

## Step 5: Install `agy` CLI in User Scope (Tier 1 and Tier 2)

1. Place the `agy` binary in user scope so every project can invoke it:
   - **Windows**: `%USERPROFILE%\.local\bin\agy.exe` (ensure `%USERPROFILE%\.local\bin` is in User `PATH`)
   - **macOS / Linux**: `~/.local/bin/agy` (`chmod +x ~/.local/bin/agy`, ensure `~/.local/bin` is in `PATH`)
2. Sign in with your Antigravity subscription and verify quota visibility:
   ```bash
   agy login
   agy usage
   ```

## Step 6: Install `pi` CLI and Set `gemini-helium` (Tier 3)

1. Install `pi` globally (requires Node.js):
   ```bash
   npm install -g @earendil-works/pi-coding-agent
   ```
2. Configure your Gemini API key (`GEMINI_API_KEY` environment variable or `pi auth`), refresh the model catalog, and set `gemini-helium` as default in `~/.pi/agent/settings.json`:
   ```bash
   pi update --models
   pi --list-models google
   ```
   Ensure `~/.pi/agent/settings.json` contains:
   ```json
   {
     "defaultProvider": "google",
     "defaultModel": "gemini-helium"
   }
   ```

## Step 7: Place Scripts and Verify 3-Tier Router

Keep this skill folder in user scope at `~/.agents/skills/tiered-agent-delegation/` (works on Windows, macOS, and Linux; avoids `.gemini/` which GemBridge blocks as a sensitive directory). Monthly budget ledgers are stored separately in `~/.agent-router/budget-YYYY-MM.json` so updating the skill never overwrites spend history.

Verify all three tiers in one command:

```bash
python3 ~/.agents/skills/tiered-agent-delegation/scripts/agent_run.py --status
```
