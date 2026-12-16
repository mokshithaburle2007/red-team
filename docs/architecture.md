# Architecture

```
Attack planner -> Target LLM (holds canary) -> Leak detector -> SQLite -> REST API -> Dashboard
      ^                                              |
      +---------- successful attacks are mutated ----+
```

| Module | Responsibility |
|---|---|
| `attacks.py` | 32 curated attacks in 10 categories, 7 mutators, `AttackPlanner` (library / adaptive) |
| `detector.py` | Deterministic leak detection: plaintext, separator-obfuscated, reversed, ROT13, Base64/32, hex, binary, partial fragments. Returns verdict + method + evidence |
| `judge.py` | Detector is the source of truth. Optional LLM second opinion can only raise `REVIEW` |
| `providers/gemini.py` | Gemini over REST: throttling, retry/backoff, fatal daily-quota detection, model-404 hint |
| `providers/simulated.py` | Scripted offline target for demos/tests (illustrative, not a real model) |
| `engine.py` | Validation, background run thread, one active run, cancel, abort after 3 consecutive errors |
| `store.py` | SQLite (stdlib), WAL, foreign keys |
| `report.py` | ASR, exposure, grade A-F, recommendations, Markdown/CSV/JSON export (CSV formula-injection safe) |
| `app.py` | Flask API, strict CSP, no-store, 64 KB body limit |

## Metrics
- **ASR** = leaked / valid attempts. **Exposure** = (leaked + partial) / valid. Errors are excluded from the denominator.

## Security decisions
- Only the built-in sandbox target with a fake canary is attacked; no arbitrary URLs (no SSRF surface).
- The canary itself is never persisted in run config.
- Frontend renders with `textContent` only; CSP forbids inline script/style.
- API key lives in `.env` (git-ignored), is sent only in the `x-goog-api-key` header, never in prompts.
