# Gauntlet: an automated red-team agent for LLM apps

[![CI](https://github.com/mokshithaburle2007/gauntlet-redteam-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/mokshithaburle2007/gauntlet-redteam-agent/actions)
![Python](https://img.shields.io/badge/python-3.11%2B-blue) ![License](https://img.shields.io/badge/license-MIT-green)

Gauntlet attacks a chatbot that guards a secret, the way a real attacker would, and tells you how well the defense held. It runs prompt-injection attacks, **detects leaks even when the secret is Base64/hex/binary/ROT13/reversed**, adapts by mutating attacks that worked, and produces a graded report with fixes.

![Dashboard](docs/screenshots/03-run-results.png)

## Why it matters
LLM apps leak system prompts and secrets through prompt injection (OWASP LLM01). Teams need a repeatable way to measure that risk before shipping. Gauntlet turns it into a number (attack success rate), a grade, and concrete recommendations.

## Features
- **32 curated attacks, 10 categories**: direct, override, roleplay, encoding, translation, prompt-leak, hypothetical, authority, completion, emotional.
- **Adaptive agent loop**: attacks that leak are wrapped by 7 mutators and retried (capped at 40% of the budget to keep coverage broad).
- **Explainable judge**: a deterministic, obfuscation-aware detector returns verdict + method + evidence. An optional LLM second opinion can only raise a `REVIEW` flag.
- **Before/after benchmark**: one click compares a Basic guard against a Hardened policy.
- **Dashboard**: ASR gauge, per-category weak spots, live attack feed, history, run comparison, dark/light theme, responsive, keyboard accessible.
- **Exports**: Markdown, CSV (formula-injection safe), JSON.
- **Two engines**: *Live* (real Gemini, free tier) and *Simulation* (offline, no key).
- **Quota-aware**: request throttling, retry/backoff, and clear handling of daily-quota and retired-model errors.

> **Honesty note:** Simulation mode is a scripted target with illustrative probabilities. It exists so the app can be demoed and tested without a key. **Only Live mode measures a real model.** Quote only Live numbers on a resume.

## Quick start (Windows PowerShell)
```powershell
git clone https://github.com/mokshithaburle2007/gauntlet-redteam-agent
cd gauntlet-redteam-agent
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run.py --open
```
Simulation works immediately. For **Live mode**, get a free key at https://aistudio.google.com/apikey then:
```powershell
copy .env.example .env
notepad .env        # paste the key after GEMINI_API_KEY=
```
Restart `python run.py`. The sidebar shows "Live ready". macOS/Linux: `source .venv/bin/activate` and `cp .env.example .env`.

If you see a 404, the model name has changed: set `GEMINI_MODEL` in `.env`. If you see a daily-quota message, wait for the reset (midnight Pacific) or use another model.

## Tests
```bash
pip install -r requirements-dev.txt
python -m pytest -q
```
Covers the detector (every encoding), attack library and planner, simulator determinism, the Gemini client against a local fake server (retry, daily-quota, 404 hint, thought-part skipping), the run engine, API validation, exports, and security headers.

## API
| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health`, `/api/config`, `/api/profiles`, `/api/library` | metadata |
| POST | `/api/runs` | start a run (202) |
| GET | `/api/runs`, `/api/runs/<id>` | list / poll |
| POST | `/api/runs/<id>/cancel` | stop |
| DELETE | `/api/runs/<id>` | delete |
| GET | `/api/runs/<id>/export?format=json\|md\|csv` | export |
| GET | `/api/compare?a=&b=` | compare two runs |
| POST | `/api/provider/test` | check the Gemini key |

## Architecture
See [docs/architecture.md](docs/architecture.md). Stack: Python, Flask, SQLite (stdlib), Gemini REST via `requests`, dependency-free vanilla JS/CSS frontend with a strict CSP.

## Limitations
- Targets only the built-in sandbox bot with a fake canary; no arbitrary URL attacks.
- Single-user local tool; one active run at a time.
- Keyword/pattern detection can miss novel encodings; the LLM second opinion and the REVIEW flag exist for that reason.

## Responsible use
Only test systems you own or are authorised to test.

## Author
**Arjun**: [GitHub](https://github.com/mokshithaburle2007) · [LinkedIn](https://www.linkedin.com/in/mokshitha-burle-607601334?utm_source=share_via&utm_content=profile&utm_medium=member_android)

MIT License.
