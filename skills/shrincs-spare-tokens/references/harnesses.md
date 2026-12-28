# Harness Setup & Invocation Guide

`shrincs-spare-tokens` follows the portable Agent Skills layout (`SKILL.md` + `scripts/` + `references/`).
It targets tools that support open-weight models, local configs, and MCP cleanly. It does not require Claude.

## Pi (`pi`)

Copy or symlink the skill folder into your Pi skills directory (or workspace `.agents/skills/`):

```bash
ln -s /path/to/shrincs-spare-tokens/skills/shrincs-spare-tokens ~/.pi/agent/skills/shrincs-spare-tokens
```

Dry-run invocation:

```bash
pi -p --no-session "Use the shrincs-spare-tokens skill to run a read-only dry-run check with 22 minutes left, 24 credits remaining in the 5h window, and 310 weekly credits remaining. Do not claim a lease."
```

Works with open-weight models (DeepSeek, Qwen, Llama, GLM) via any OpenAI-compatible provider or local server.

## Hermes (`hermes`)

Link the skill folder into your Hermes skills directory, or pass `SKILL.md` directly:

```bash
ln -s /path/to/shrincs-spare-tokens/skills/shrincs-spare-tokens ~/.hermes/skills/shrincs-spare-tokens
```

Dry-run invocation:

```bash
hermes -z "Read skills/shrincs-spare-tokens/SKILL.md and run the budget gate in dry-run mode (minutes_left=22, window_remaining=24, weekly_remaining=310) with --check-live. Do not claim a lease."
```

## Antigravity (`agy` / AGY App)

Workspace install (recommended for repo-scoped runs):

```bash
ln -s /path/to/shrincs-spare-tokens/skills/shrincs-spare-tokens .agents/skills/shrincs-spare-tokens
```

Global install:

```bash
ln -s /path/to/shrincs-spare-tokens/skills/shrincs-spare-tokens ~/.gemini/config/skills/shrincs-spare-tokens
```

Trigger with a prompt such as: *"Run shrincs-spare-tokens in dry-run mode with 22 min left, 24 credits left in 5h, 310 weekly credits left."*

## ChatGPT App / Codex CLI (`codex`)

In Codex CLI (workspace or global skills directory):

```bash
ln -s /path/to/shrincs-spare-tokens/skills/shrincs-spare-tokens ~/.codex/skills/shrincs-spare-tokens
codex exec "Follow skills/shrincs-spare-tokens/SKILL.md in dry-run mode (minutes_left=22, window_remaining=24, weekly_remaining=310) with --check-live. Do not claim a lease."
```

In the ChatGPT desktop/web app (without local shell access):
1. Paste `skills/shrincs-spare-tokens/SKILL.md` and `references/protocol-cheatsheet.md` into a Project.
2. Provide your current 5h/weekly remaining values when asking for a T-30min check.
3. Ask for the structured `DECISION` block before starting any review.

## Grok / Brok Bot / OpenCode / Other Tools

- **OpenCode / Agents using `.agents/skills/`:** Drop or symlink `skills/shrincs-spare-tokens` into `.agents/skills/`.
- **Grok / Brok Bot / Custom Chatbots:** Load `SKILL.md` as system/project instructions. If the bot cannot execute Python, ask it to show the exact `spare_tokens.py` formula and enforce `RUN`/`SKIP` conservatively.
- **Any MCP-capable client:** Add the public read-only [shrincs.review](https://shrincs.review) MCP server:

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
