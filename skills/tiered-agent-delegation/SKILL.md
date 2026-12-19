---
name: tiered-agent-delegation
description: Guide full cross-platform setup (Windows, macOS, Linux) of Gemini App + GemBridge + Tailscale Funnel + agy + pi, auto-detect the user's installed CLIs and subscriptions to recommend the best Model x Harness routing profile (--detect / --init), and delegate phased coding implementation, unit tests, and scoped verification via scripts/agent_run.py and scripts/pi_run.py. Use whenever the user asks to set up Gemini App remote MCP with multi-tier quotas, detect/recommend agent pairings, check remaining delegation quota, delegate coding or tests to agy or pi, outsource implementation stages, or mentions "交給 agy", "交給 pi", "外包實作", "分階段派發", or "三層路由".
---

# tiered-agent-delegation

Connect Gemini App (Web and Mobile) to a local Windows, macOS, or Linux machine via GemBridge so Gemini App acts as the main brain (architecture, requirements, test cases, diff review) while scoped coding stages route automatically across the user's available subscriptions and API budgets.

## When to Use

- The user wants to set up or troubleshoot Gemini App + GemBridge + Tailscale Funnel + `agy` + `pi` on Windows, macOS, or Linux.
- The user wants to auto-detect their machine's CLIs, subscriptions, and API keys to recommend an optimal **Model x Harness** pairing (`--detect` / `--init`).
- The user wants to check remaining quota across Antigravity Gemini, Antigravity Claude, Ultra third-party coding agents, and the monthly `pi` API ledger.
- The user asks to plan a feature or refactor and delegate scoped coding or unit tests to local worker CLIs.
- Do not use for trivial edits under 10 lines, pure architecture discussions, git write operations, or device/ADB mutations.

## First-Time Setup & Auto-Detection

1. For a brand-new machine (Windows, macOS, or Linux), follow `references/setup-guide.md` step by step (including importing this skill into Gemini App).
2. Auto-detect installed CLIs, subscription tiers, and API keys, then review the recommended **Model x Harness** profile (big models on lean harnesses like `pi` to save tokens; smaller models on richer harnesses like `agy`):

```bash
python3 ~/.agents/skills/tiered-agent-delegation/scripts/agent_run.py --detect
```

3. Save the recommended profile to `~/.agent-router/config.json` (user state stays outside the skill folder):

```bash
python3 ~/.agents/skills/tiered-agent-delegation/scripts/agent_run.py --init
```

## Daily Phased Delegation Steps

1. **Check quota and git state before delegating**
   Run the unified status check (requires GemBridge Power mode):

   ```bash
   python3 ~/.agents/skills/tiered-agent-delegation/scripts/agent_run.py --status
   ```

   - Reads `~/.agent-router/config.json` if present, otherwise defaults to `agy-gemini` -> `agy-claude` -> `pi-api` with a 5% IDE reserve floor.
   - Tier 3 (`pi-api`, `gemini-helium` via `scripts/pi_run.py`) is metered against `~/.agent-router/budget-YYYY-MM.json` ($8.50 soft warn + auto `minimal` thinking, $9.50 hard auto-cutoff with exit code `42`, auto-resets on the 1st of each month).
   - If `next_tier=NONE_ALL_EXHAUSTED`, stop and report all reset timestamps to the user.
   - Run `git status --short` first to separate pre-existing changes from worker edits.

2. **Plan stages and define strict scope**
   Break work into small verifiable stages (1 to 3 files per stage: e.g., Stage 1 core logic, Stage 2 integration, Stage 3 unit tests and edge cases). Specify exact Allowed Files, edge cases, acceptance criteria, and forbid git writes, device commands, or invoking any agent CLI.

3. **Dispatch one stage at a time via `scripts/agent_run.py`**
   Pick `--task-size routine` (default: small model + richer harness) or `--task-size heavy` (larger model + leaner harness):

   ```bash
   python3 ~/.agents/skills/tiered-agent-delegation/scripts/agent_run.py \
     --task-size routine \
     --label "stage-1-core" \
     --workdir "/path/to/repo" \
     --prompt-file "/tmp/stage1.txt"
   ```

   - For runs expected to take longer than 15 seconds, submit as an asynchronous background job and poll until complete.
   - Optional flags: `--force-tier auto|agy-gemini|agy-claude|agy-api|pi-ultra|pi|claude-cli`, `--allow-shell` (for `pi` allowlisted build/test commands), `--gemini-model <id>`, `--claude-model <id>`, `--min-reserve-pct <int>`, `--thinking <level>`.

4. **Verify every stage before proceeding**
   Never trust a worker summary blindly:
   - Check `[agent-router]` and `[pi-budget]` output. If exit code is `42`, stop delegating immediately and notify the user.
   - Run `git status --short` and `git diff --stat` to confirm only Allowed Files changed; revert out-of-scope edits immediately.
   - Review the full `git diff` and run unit tests or build checks yourself.
   - Report the verified stage outcome, executing tier, and remaining quota before moving to the next stage.

## Gotchas & Compliance Rules

- **Third-party subscription policy**: Official Google subscription login inside `pi` is only available via the **Google AI Ultra** eligible coding agents program (not Google AI Pro). Never reuse Antigravity OAuth tokens or unofficial proxies inside `pi`.
- **State vs. skill separation**: Scripts live inside `~/.agents/skills/tiered-agent-delegation/scripts/`, while personal routing config (`~/.agent-router/config.json`) and monthly ledgers (`~/.agent-router/budget-YYYY-MM.json`) stay in `~/.agent-router/`.
- **Never use `--dangerously-skip-permissions`**: `agy` strictly uses `--mode accept-edits --disable-slash-commands`; `claude` strictly uses `--permission-mode acceptEdits`.
- **No recursive delegation**: Both scripts enforce `AGENT_DELEGATED=1` / `PI_DELEGATED=1` guards (exit code `43`) to prevent infinite loops.
- **Budget calibration**: If the Gemini API key is also used outside `pi`, sync the ledger with `python3 ~/.agents/skills/tiered-agent-delegation/scripts/pi_run.py --set-spent <USD>`.
