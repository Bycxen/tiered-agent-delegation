---
name: tiered-agent-delegation
description: Guide full cross-platform setup (Windows, macOS, Linux) of Gemini App + GemBridge + Tailscale Funnel + agy + pi, and delegate phased coding implementation, unit tests, and scoped verification via the cross-platform Python 3-tier quota router (scripts/agent_run.py: Tier 1 Antigravity agy Gemini, Tier 2 Antigravity agy Claude with 5% IDE reserve, Tier 3 pi CLI on the $10/month Gemini API budget via scripts/pi_run.py). Use whenever the user asks to set up Gemini App remote MCP with multi-tier quotas, check remaining delegation quota, delegate coding or tests to agy or pi, outsource implementation stages, or mentions "交給 agy", "交給 pi", "外包實作", "分階段派發", or "三層路由".
---

# tiered-agent-delegation

Connect Gemini App (Web and Mobile) to a local Windows, macOS, or Linux machine via GemBridge so the main brain handles architecture, requirements, test cases, and diff review while scoped implementation stages route automatically across three quota tiers.

## When to Use

- The user wants to set up or troubleshoot Gemini App + GemBridge + Tailscale Funnel + `agy` + `pi` on Windows, macOS, or Linux.
- The user wants to check remaining quota across Antigravity Gemini, Antigravity Claude, and the monthly `pi` API ledger.
- The user asks to plan a feature or refactor and delegate scoped coding or unit tests to local `agy` or `pi`.
- Do not use for trivial edits under 10 lines, pure architecture discussions, git write operations, or device/ADB mutations.

## First-Time Setup

When the user asks to install or configure this workflow on a new machine (Windows, macOS, or Linux), follow `references/setup-guide.md` step by step. Always verify the final setup with:

```bash
python3 ~/.agents/skills/tiered-agent-delegation/scripts/agent_run.py --status
```

On Windows PowerShell, `python` or `python3` both work with `$HOME/.agents/skills/tiered-agent-delegation/scripts/agent_run.py`.

## Daily Phased Delegation Steps

1. **Check 3-tier quota and git state before delegating**
   Run the cross-platform status check (requires GemBridge Power mode):

   ```bash
   python3 ~/.agents/skills/tiered-agent-delegation/scripts/agent_run.py --status
   ```

   - Tier 1 (`agy-gemini`, default `gemini-helium-medium`) runs when Gemini Weekly > 5% and 5-hour > 5%.
   - Tier 2 (`agy-claude`, default `claude-sonnet-5-5-medium`) runs when Claude Weekly > 5% and 5-hour > 5% (not `disabled`).
   - Tier 3 (`pi`, `gemini-helium` via `scripts/pi_run.py`) runs when both subscription pools are below reserve or disabled, metered against `~/.agent-router/budget-YYYY-MM.json` ($8.50 soft warn + auto `minimal` thinking, $9.50 hard auto-cutoff with exit code `42`, auto-resets on the 1st of each month).
   - If `next_tier=NONE_ALL_EXHAUSTED`, stop and report all reset timestamps to the user.
   - Run `git status --short` first to separate pre-existing changes from worker edits.

2. **Plan stages and define strict scope**
   Break work into small verifiable stages (1 to 3 files per stage: for example Stage 1 core logic, Stage 2 integration, Stage 3 unit tests and edge cases). Specify exact Allowed Files, edge cases, acceptance criteria, and forbid git writes, device commands, or invoking any agent CLI.

3. **Dispatch one stage at a time via `scripts/agent_run.py`**
   Write the stage prompt to a temporary file or pass via `--prompt` (use `--allow-shell` only when Tier 3 `pi` must run allowlisted build/test commands; on Tier 1/2 `agy`, keep safe `--mode accept-edits` and run tests yourself):

   ```bash
   python3 ~/.agents/skills/tiered-agent-delegation/scripts/agent_run.py \
     --label "stage-1-core" \
     --workdir "/path/to/repo" \
     --prompt-file "/tmp/stage1.txt"
   ```

   - For runs expected to take longer than 15 seconds, submit as an asynchronous background job and poll until complete.
   - Optional flags: `--force-tier auto|agy-gemini|agy-claude|pi`, `--gemini-model <id>`, `--claude-model <id>`, `--min-reserve-pct <int>`, `--thinking <level>`.

4. **Verify every stage before proceeding**
   Never trust a worker summary blindly:
   - Check `[agent-router]` and `[pi-budget]` output. If exit code is `42`, stop delegating immediately and notify the user.
   - Run `git status --short` and `git diff --stat` to confirm only Allowed Files changed; revert out-of-scope edits immediately.
   - Review the full `git diff` and run unit tests or build checks yourself.
   - Report the verified stage outcome, executing tier, and remaining quota before moving to the next stage.

## Gotchas

- **State vs. skill separation**: Scripts live inside the skill directory (`scripts/`), while monthly spend ledgers live in `~/.agent-router/budget-YYYY-MM.json` so updating or sharing the skill never overwrites or leaks spend history.
- **Never use `agy --dangerously-skip-permissions`**: `scripts/agent_run.py` strictly uses `--mode accept-edits --disable-slash-commands`.
- **No recursive delegation**: Both scripts enforce `AGENT_DELEGATED=1` / `PI_DELEGATED=1` guards (exit code `43`) to prevent infinite loops.
- **Retry cap**: On non-quota failures, do not retry more than once; fall back to handling directly to avoid burning quota.
- **Budget calibration**: If the Gemini API key is also used outside `pi`, sync the ledger with `python3 ~/.agents/skills/tiered-agent-delegation/scripts/pi_run.py --set-spent <USD>`.
