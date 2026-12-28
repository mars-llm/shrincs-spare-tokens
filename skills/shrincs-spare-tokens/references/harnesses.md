# Harness Setup & Feature Guide

`shrincs-spare-tokens` uses the plain Agent Skills layout (`SKILL.md` + `scripts/` + `references/`) and zero-dependency Python. It works well with open-weight models (DeepSeek, Qwen, Llama, GLM) and does not require Claude.

## Shared Read-Only MCP Server

Any MCP-capable harness can mount the public read-only `shrincs.review` endpoint (zero credentials required):

```json
{
  "mcpServers": {
    "shrincs-review": {
      "type": "http",
      "url": "https://shrincs.review/api/v1/mcp"
    }
  }
}
```

## Pi (`pi`)

- **Discovery paths:** `~/.pi/agent/skills/shrincs-spare-tokens` (global) or `.agents/skills/shrincs-spare-tokens` (workspace).
- **Key features:** `--skill <path>` direct loading, `--approve` project trust for non-interactive runs, ephemeral `--no-session` sweeps, explicit open-weight routing (`--model <provider>/<model>`), and `pi mcp` for HTTP MCP servers.
- **Two sanctioned modes (never disable safety extensions):**
  - **Interactive (shell + live `--check-live`):** Run `pi --skill ./skills/shrincs-spare-tokens`, switch to `/mode code`, and approve the `spare_tokens.py` command in the UI.
  - **Non-interactive read-only dry-run:** Pass `--tools read`. The skill follows Path B (`SKILL.md`), reads `preferences.example.json` (or your supplied limits), computes the exact formula without shell execution, and prints the 5-line `DECISION` block cleanly (`SHRINCS_STATUS: not checked`).

```bash
ln -s /path/to/shrincs-spare-tokens/skills/shrincs-spare-tokens ~/.pi/agent/skills/shrincs-spare-tokens

# Interactive (full shell + --check-live)
pi --skill ./skills/shrincs-spare-tokens

# Non-interactive read-only dry-run (works under strict interactive-approval policies)
pi --skill ./skills/shrincs-spare-tokens --approve --model <provider>/<model> -p --no-session --tools read \
  "Use shrincs-spare-tokens to run a dry-run check (minutes_left=22, window_remaining=24, weekly_remaining=310). Print the 5-line DECISION block."
```

## Hermes (`hermes`)

- **Discovery path:** `~/.hermes/skills/shrincs-spare-tokens`.
- **Key features:** Native skill preloading (`hermes chat -s shrincs-spare-tokens --in . -Q --oneshot`), multi-provider open-weight routing, and runtime privacy-gate enforcement.
- **Note on privacy gates:** If Hermes blocks tool calls via its privacy gate, let it fail closed and fix the gate hook cleanly. Never bypass it.

```bash
ln -s /path/to/shrincs-spare-tokens/skills/shrincs-spare-tokens ~/.hermes/skills/shrincs-spare-tokens

hermes chat -s shrincs-spare-tokens --in . -Q --oneshot \
  -q "Run a dry-run check (minutes_left=22, window_remaining=24, weekly_remaining=310). Print the 5-line DECISION block. Do not claim a lease."
```

## Antigravity (`agy` / AGY App)

- **Discovery paths:** `.agents/skills/shrincs-spare-tokens` (workspace, highest priority) or `~/.gemini/config/skills/shrincs-spare-tokens` (global).
- **Key features:** Progressive disclosure (only frontmatter `name` + `description` load until invoked), `mcp_config.json` for `shrincs.review` MCP, and explicit `/schedule` or Automations for user-approved T-30min checks.

```bash
ln -s /path/to/shrincs-spare-tokens/skills/shrincs-spare-tokens .agents/skills/shrincs-spare-tokens
# or global:
ln -s /path/to/shrincs-spare-tokens/skills/shrincs-spare-tokens ~/.gemini/config/skills/shrincs-spare-tokens
```

Invoke with: *"Run shrincs-spare-tokens in dry-run mode with 22 min left, 24 credits left in 5h, and 310 weekly credits left."*

## ChatGPT App / Codex CLI (`codex`)

- **Discovery paths (Codex CLI):** `~/.codex/skills/shrincs-spare-tokens` (global) or `.agents/skills/shrincs-spare-tokens` (workspace).
- **Key features:** `--sandbox read-only` for safe dry-run checks, `--sandbox workspace-write` when cloning a fork into a temp workspace, and approval prompts before outbound HTTP calls (`--check-live` exposes your client IP to `shrincs.review`).

```bash
ln -s /path/to/shrincs-spare-tokens/skills/shrincs-spare-tokens ~/.codex/skills/shrincs-spare-tokens

codex exec --sandbox read-only \
  "Read skills/shrincs-spare-tokens/SKILL.md and run python3 skills/shrincs-spare-tokens/scripts/spare_tokens.py check --minutes-left 22 --window-remaining 24 --weekly-remaining 310 --dry-run --format summary. Do not claim a lease."
```

In the **ChatGPT desktop/web app** (without local shell access):
1. Add `skills/shrincs-spare-tokens/SKILL.md` and `references/protocol-cheatsheet.md` to a Project.
2. Give your current 5-hour and weekly remaining numbers when requesting a T-30min check.
3. Require the 5-line `DECISION` block before starting any review.

## OpenCode

- **Discovery path:** `.agents/skills/shrincs-spare-tokens` (workspace) or global skills folder.
- **Key features:** OpenAI-compatible local/open-weight model endpoints and HTTP MCP integration pointing to `https://shrincs.review/api/v1/mcp`.

## Grok / Brok Bot / Custom Chatbots

- Load `SKILL.md` (and `references/protocol-cheatsheet.md` if context allows) as system or project instructions.
- If the bot cannot run Python, ask it to show the exact `usable_5h`, `usable_weekly`, and `spendable` arithmetic and default to `SKIP` when any input is missing.
