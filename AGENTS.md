# AGENTS.md

Specification for coding agents and harness integrators working in `mars-llm/shrincs-spare-tokens`.

## Purpose

Provide a portable Agent Skill (`skills/shrincs-spare-tokens/`) and a zero-dependency Python CLI (`spare_tokens.py`) that uses expiring surplus in the final 30 minutes of a 5-hour quota window to run at most one scoped [shrincs.review](https://shrincs.review) task while protecting weekly and 5-hour reserves.

## Directory Layout

```text
.
├── AGENTS.md
├── LICENSE
├── README.md
├── assets/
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

1. A host harness loads `skills/shrincs-spare-tokens/SKILL.md` (and `references/` only when needed).
2. `spare_tokens.py status` checks the local non-secret config (`~/.config/shrincs-spare-tokens/preferences.json`, mode `0600`).
3. On first run, the harness interviews the user (4 questions) and writes preferences via `spare_tokens.py init`.
4. `spare_tokens.py check` evaluates `minutes_left <= trigger_minutes`, `usable_5h`, `usable_weekly`, and `spendable = min(usable_5h, usable_weekly)`.
5. When `--check-live` is passed, `spare_tokens.py` performs one read-only GET request to `https://shrincs.review/api/v1/status` and stops with `SKIP` if HTTP status is not `200` or `mode != "normal"`.
6. Use `--format summary` for the exact 5-line `DECISION` block (default `--format json`).
7. When `dry_run` is active (default), stop after reporting the result and claim zero leases.

## Environment Variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `SHRINCS_SPARE_TOKENS_CONFIG` | `~/.config/shrincs-spare-tokens/preferences.json` | Overrides the local non-secret preference file path (`--config` flag takes precedence). |

## Exit Codes (`spare_tokens.py`)

- `0`: `RUN` decision, or `init`/`status` succeeded.
- `10`: `SKIP` decision (reserve protected, outside trigger window, missing weekly input, or platform paused/unreachable).
- `2`: Invalid arguments, secret-like key detected, or malformed preference file.

## Verification Commands

```bash
python3 -W error::ResourceWarning -m unittest discover -s tests -v
python3 skills/shrincs-spare-tokens/scripts/spare_tokens.py --help
python3 skills/shrincs-spare-tokens/scripts/spare_tokens.py check --minutes-left 22 --window-remaining 24 --weekly-remaining 310 --dry-run
python3 skills/shrincs-spare-tokens/scripts/spare_tokens.py check --minutes-left 22 --window-remaining 24 --weekly-remaining 310 --dry-run --format summary
```

## Conventions

- Write all code, docs, and comments in English using ASD-STE100 style: short sentences, active voice, one idea per sentence.
- Avoid AI clichés, filler adjectives, and marketing hype.
- Keep zero external runtime dependencies in `spare_tokens.py` (Python 3.10+ stdlib only).
- Keep `README.md` concise and human-focused; put agent specifications and schema details in `AGENTS.md` or `references/`.

## Hard Boundaries

- Never store API keys, tokens, cookies, passwords, or personal identifiers in `preferences.json`.
- Never weaken `weekly_reserve_pct`, `window_buffer_pct`, secret-key rejection, or fail-closed `SKIP` handling.
- Never execute untrusted contributor code outside a rootless `--network=none` container with zero mounted secrets (Protocol **F2**).
- Never open issues, PRs, or comments outside `shrincsnet` (Protocol **F4**).
- Never fabricate X links, URLs, benchmark numbers, or harness test results.
- Never commit `.tty0.json`, `.state/`, `preferences.json`, `.env*`, or local paths.
