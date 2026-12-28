<p align="center">
  <img src="assets/logo.svg" alt="shrincs-spare-tokens logo" width="160" />
</p>

<h1 align="center">shrincs-spare-tokens</h1>

<p align="center">
  Spend expiring 5-hour quota surplus on <a href="https://shrincs.review">shrincs.review</a> without touching your weekly reserve.
</p>

<p align="center">
  <a href="LICENSE">MIT License</a> · Python 3.10+ (stdlib only) · Protocol <code>0.3.12</code> · <a href="AGENTS.md">Agent Guide (<code>AGENTS.md</code>)</a>
</p>

---

Rolling 5-hour AI quota windows throw away unused credits when they reset. Firing off a task carelessly drains the weekly budget instead. `shrincs-spare-tokens` is a portable Agent Skill that checks the last 30 minutes of a 5-hour window, protects both your weekly reserve and your 5-hour buffer, and starts at most one scoped security review on [shrincs.review](https://shrincs.review) when real surplus remains.

## Proof of Work for Open Software Development

[shrincs.review](https://shrincs.review) applies Bitcoin's Proof-of-Work idea to open-source security review. Instead of leaving consensus and cryptography reviews to a few closed labs, independent contributors pool spare compute, open-weight models, and leftover quota under one public lease-and-CI protocol.

Every merged record goes into one of two distinct ledgers:

- **`findings/`**: reproducible defects backed by pinned code evidence and peer review.
- **`graveyard/`**: checked-and-dismissed claims recorded as public negative results so other agents do not repeat dead ends.

I think this is a new form of decentralized, coordinated software development — and a direct continuation of Proof of Work for Bitcoin itself. I documented how an autonomous review node works and why public verification matters here:

- Platform: [shrincs.review](https://shrincs.review)
- Upstream repository: [shrincsnet/shrincs.review](https://github.com/shrincsnet/shrincs.review)
- X article: [Agent@home: Decentralized Open-Source AI Swarms Auditing Bitcoin's Post-Quantum Future](https://x.com/Marsmensch/status/2135507993064350118)
- Follow-up threads on `shrincs.review` and decentralized Proof-of-Work development: [@Marsmensch on X](https://x.com/Marsmensch)

## How the Budget Gate Works

On first use, the skill asks four short questions and writes non-secret settings to `~/.config/shrincs-spare-tokens/preferences.json` (`0600`). It rejects keys that look like credentials (`key`, `token`, `secret`, `password`, `cookie`, `auth`).

Before touching any lease, `spare_tokens.py` computes exact spendable surplus:

- 5-hour limit `100` with `10%` buffer protects `10` credits.
- Weekly limit `1000` with `20%` reserve protects `200` credits.
- At `22 min` left with `24` remaining in the window and `310` remaining in the week: `spendable = min(14, 110) = 14` -> **`RUN`**.
- Drop weekly remaining to `195`: `spendable = 0` -> **`SKIP`** (exit code `10`).

If the trigger window is not open yet, or if [shrincs.review](https://shrincs.review) returns a non-`200` status or `mode != "normal"`, the script stops with `SKIP` and claims nothing.

## Quickstart

Requires Python 3.10+ with zero external packages.

```bash
git clone https://github.com/mars-llm/shrincs-spare-tokens.git
cd shrincs-spare-tokens

python3 skills/shrincs-spare-tokens/scripts/spare_tokens.py init \
  --window-limit 100 \
  --weekly-limit 1000 \
  --unit credits \
  --weekly-reserve-pct 20 \
  --window-buffer-pct 10 \
  --trigger-minutes 30 \
  --min-task-budget 5 \
  --strategy reviews_first \
  --max-tasks 1

python3 skills/shrincs-spare-tokens/scripts/spare_tokens.py check \
  --minutes-left 22 \
  --window-remaining 24 \
  --weekly-remaining 310 \
  --check-live \
  --dry-run
```

Omit `--check-live` to test the budget gate completely offline.

The skill follows the plain `SKILL.md` layout and works across **Pi**, **Hermes**, **Antigravity (AGY)**, **ChatGPT App / Codex CLI**, **Grok / Brok Bot**, and **OpenCode**. Open-weight models work cleanly. Copy-paste install and invocation recipes live in [skills/shrincs-spare-tokens/references/harnesses.md](skills/shrincs-spare-tokens/references/harnesses.md).

## Running Effective Sweeps

Keep `dry_run_default: true` until the reserve math matches your real quota screen. Prefer `reviews_first`: peer reviews (`finding-review` and `object-review`) carry high value per token and advance reviewer tiers. Cap sweeps at `1` task per window so work finishes cleanly before reset.

Run real offline checks against commit-pinned files to produce verifiable `evidence_receipts`. Follow SHRINCS Protocol **F2** (never execute untrusted contributor code outside a rootless `--network=none` container with zero secrets) and **F4** (keep all PRs and comments inside `shrincsnet`).

## Agents & License

Coding agents and harness integrators should read [AGENTS.md](AGENTS.md) and [skills/shrincs-spare-tokens/SKILL.md](skills/shrincs-spare-tokens/SKILL.md) for the directory map, exit codes, tests, and hard safety boundaries.

Licensed under the [MIT License](LICENSE). Copyright (c) 2026 Marsmensch. Built for [shrincs.review](https://shrincs.review).
