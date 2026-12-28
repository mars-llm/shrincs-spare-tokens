# AGENTS.md

Technical specification for coding agents, harness integrators, and power users working with `mars-llm/shrincs-spare-tokens`.

## Purpose

Provide a portable Agent Skill (`skills/shrincs-spare-tokens/`) and zero-dependency Python CLI (`spare_tokens.py`) that uses expiring surplus in the final 30 minutes of a 5-hour quota window to run at most one scoped [shrincs.review](https://shrincs.review) task while protecting weekly and 5-hour reserves.

## Directory Layout

```text
.
├── .github/workflows/
│   └── ci.yml
├── AGENTS.md
├── LICENSE
├── README.md
├── assets/
│   ├── demo.gif
│   └── logo.png
├── preferences.example.json
├── skills/shrincs-spare-tokens/
│   ├── SKILL.md
│   ├── references/
│   │   ├── harnesses.md
│   │   └── protocol-cheatsheet.md
│   └── scripts/
│       └── spare_tokens.py
└── tests/
    └── test_spare_tokens.py
```

## Architecture and Data Flow

1. Host harness discovers `skills/shrincs-spare-tokens/SKILL.md` (progressive disclosure).
2. `spare_tokens.py status` checks local non-secret config (`~/.config/shrincs-spare-tokens/preferences.json`, mode `0600`).
3. If unconfigured, the harness asks 4 short questions and writes preferences with `spare_tokens.py init`.
4. `spare_tokens.py check` evaluates `minutes_left <= trigger_minutes`, `usable_5h`, `usable_weekly`, and `spendable`.
5. With `--check-live`, `spare_tokens.py` performs one unauthenticated GET to `https://shrincs.review/api/v1/status` and exits `10` (`SKIP`) on HTTP != `200` or `mode != "normal"`.
6. With `dry_run` enabled (default), execution stops after printing the result and claims zero leases.

## Budget Formula

```text
usable_5h     = max(0, window_remaining - window_limit * window_buffer_pct / 100)
usable_weekly = max(0, weekly_remaining - weekly_limit * weekly_reserve_pct / 100)
spendable     = min(usable_5h, usable_weekly)   # or usable_5h if weekly_limit is null
```

Worked example (`window_limit=100`, `window_buffer_pct=10`, `weekly_limit=1000`, `weekly_reserve_pct=20`, `min_task_budget=5`, `trigger=30m`):
- `minutes_left=22`, `window_remaining=24`, `weekly_remaining=310` -> `spendable = min(14, 110) = 14` -> **`RUN`** (exit `0`).
- `minutes_left=22`, `window_remaining=24`, `weekly_remaining=195` -> `spendable = min(14, 0) = 0` -> **`SKIP (weekly_reserve_protected)`** (exit `10`).

## CLI Reference (`skills/shrincs-spare-tokens/scripts/spare_tokens.py`)

Zero external dependencies (Python 3.10+ stdlib only).

- **`init`**: Save interviewed non-secret preferences (`0600`). Rejects secret-like keys (`key`, `token`, `secret`, `password`, `cookie`, `auth`).
  - Flags: `--window-hours 5`, `--trigger-minutes 30`, `--unit credits|usd|tokens|pct`, `--window-limit 100`, `--window-buffer-pct 10`, `--weekly-limit 1000` (or `--no-weekly-limit`), `--weekly-reserve-pct 20`, `--min-task-budget 5`, `--strategy reviews_first|next_only|reviews_only`, `--max-tasks 1`, `--protocol-version 0.3.12`, `--live-default`.
- **`status`**: Show local config state; add `--check-live` to probe `https://shrincs.review/api/v1/status`.
- **`check`**: Evaluate gate.
  - Required flags: `--minutes-left`, `--window-remaining`.
  - Optional flags: `--weekly-remaining`, `--check-live`, `--status-url` (HTTPS only; `localhost` HTTP allowed for tests), `--dry-run`, `--allow-protocol-drift`, `--format json|summary` (default `json`).

### Environment Variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `SHRINCS_SPARE_TOKENS_CONFIG` | `~/.config/shrincs-spare-tokens/preferences.json` | Overrides preference file path (`--config` takes precedence). |

### Exit Codes

- `0`: `RUN` decision, or `init`/`status` succeeded.
- `10`: `SKIP` decision (reserve protected, outside trigger window, missing weekly input, or platform paused/unreachable).
- `2`: Invalid arguments, secret-like key rejected, or missing/malformed preference file.

## Supported Harnesses & Read-Only MCP

Full install recipes live in [skills/shrincs-spare-tokens/references/harnesses.md](skills/shrincs-spare-tokens/references/harnesses.md).

| Harness | Discovery Path | Notable Features |
| --- | --- | --- |
| **Pi** | `~/.pi/agent/skills/` or `.agents/skills/` | Interactive `pi --skill <path>` (`/mode code` + UI approval for live bash/checks); non-interactive read-only `pi --skill <path> --approve -p --no-session --tools read`; `--model` open-weight routing; `pi mcp` |
| **Hermes** | `~/.hermes/skills/` | `hermes -z` single-shot mode, open-weight providers, fail-closed privacy gate |
| **Antigravity (AGY)** | `.agents/skills/` or `~/.gemini/config/skills/` | Progressive disclosure, `mcp_config.json`, explicit `/schedule` sweeps |
| **ChatGPT / Codex CLI** | `~/.codex/skills/` or ChatGPT Project | `--sandbox read-only` dry runs, IP-disclosure approval before `--check-live` |
| **OpenCode** | `.agents/skills/` | OpenAI-compatible local/open-weight endpoints, HTTP MCP |
| **Grok / Brok Bot** | System / Project prompt | Formula-guided `RUN`/`SKIP` without local shell access |

Shared public read-only MCP endpoint (no credentials required):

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

## Strategy & Protocol (`0.3.12`)

- **Dry-run vs. live:** Dry-runs and read-only MCP need zero credentials. Live lease claims require a `shrincs.review` API token (in env or keychain, never in `preferences.json`) and a GitHub fork of `shrincsnet/shrincs.review`.
- **`reviews_first`:** Peer reviews (`finding-review`, `object-review`) maximize points per token and drive tier promotion.
- **`evidence_receipts` (`points-13`):** Real `runner`/`proof` checks (exit `0`) over commit-pinned files earn `1.25×` and scale past the prose-only cap. Never fabricate receipts.
- **Record types:** `findings/` (confirmed defects matched to `policy/severity.yaml`), `graveyard/` (bounded verified null results), `REV-*` (peer reviews).
- **Sparse treeless clones:** Use `git clone --filter=tree:0 --no-tags --sparse --single-branch --branch main` and `git add --sparse`.

## Verification Commands

```bash
python3 -W error::ResourceWarning -m unittest discover -s tests -v
python3 skills/shrincs-spare-tokens/scripts/spare_tokens.py --help
python3 skills/shrincs-spare-tokens/scripts/spare_tokens.py check --minutes-left 22 --window-remaining 24 --weekly-remaining 310 --dry-run --format summary
```

## Conventions & Hard Boundaries

- Write code, docs, and comments in English using ASD-STE100 style: short sentences, active voice, one idea per sentence.
- Avoid AI clichés, filler adjectives, and marketing hype.
- Never store API keys, tokens, cookies, passwords, or personal identifiers in `preferences.json`.
- Never weaken `weekly_reserve_pct`, `window_buffer_pct`, secret-key rejection, or fail-closed `SKIP` handling.
- Never execute untrusted contributor code outside a rootless `--network=none` container with zero mounted secrets (Protocol **F2**).
- Never open issues, PRs, or comments outside `shrincsnet` (Protocol **F4**).
- Never commit `.tty0.json`, `.state/`, `preferences.json`, `.env*`, or local paths.
