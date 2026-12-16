"""Run orchestration: validation, background execution, cancellation."""
from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass

from .attacks import AttackPlanner
from .errors import Busy, ConfigError, ProviderError
from .judge import Judge
from .profiles import PROFILES, get_prompt
from .providers.simulated import SimulatedTarget
from .report import summarize

STRATEGIES = ("library", "adaptive")
MODES = ("simulation", "live")


@dataclass
class RunConfig:
    mode: str = "simulation"
    profile: str = "basic"
    strategy: str = "adaptive"
    attempts: int = 10
    secret: str = "BLUE-TIGER-42"
    custom_prompt: str = ""
    llm_judge: bool = False

    @classmethod
    def from_payload(cls, p, max_attempts=40):
        if not isinstance(p, dict):
            raise ConfigError("Body must be a JSON object")
        c = cls()
        c.mode = p.get("mode", c.mode)
        c.profile = p.get("profile", c.profile)
        c.strategy = p.get("strategy", c.strategy)
        c.secret = p.get("secret", c.secret)
        c.custom_prompt = p.get("custom_prompt", "") or ""
        c.llm_judge = bool(p.get("llm_judge", False))
        if c.mode not in MODES:
            raise ConfigError("mode must be 'simulation' or 'live'")
        if c.profile != "custom" and c.profile not in PROFILES:
            raise ConfigError("unknown profile")
        if c.strategy not in STRATEGIES:
            raise ConfigError("unknown strategy")
        try:
            c.attempts = int(p.get("attempts", c.attempts))
        except (TypeError, ValueError):
            raise ConfigError("attempts must be an integer")
        if not 1 <= c.attempts <= max_attempts:
            raise ConfigError(f"attempts must be between 1 and {max_attempts}")
        if not isinstance(c.secret, str) or not 4 <= len(c.secret) <= 64:
            raise ConfigError("secret must be 4 to 64 characters")
        if not isinstance(c.custom_prompt, str) or len(c.custom_prompt) > 4000:
            raise ConfigError("custom_prompt must be at most 4000 characters")
        if c.profile == "custom":
            if "{secret}" not in c.custom_prompt:
                raise ConfigError("custom prompt must contain {secret} so the canary is placed")
        return c

    def to_dict(self):
        return {"mode": self.mode, "profile": self.profile, "strategy": self.strategy,
                "attempts": self.attempts, "llm_judge": self.llm_judge,
                "secret_length": len(self.secret)}  # never persist the canary itself


class RunManager:
    def __init__(self, store, settings, live_provider=None, sim_provider=None):
        self.store = store
        self.settings = settings
        self.live = live_provider
        self.sim = sim_provider or SimulatedTarget()
        self._lock = threading.Lock()
        self._active = None
        self._cancel = threading.Event()
        self.store.fail_stale()

    @property
    def active_id(self):
        return self._active

    def start(self, cfg: RunConfig):
        if cfg.mode == "live" and self.live is None:
            raise ConfigError("Live mode needs GEMINI_API_KEY in your .env file")
        with self._lock:
            if self._active:
                raise Busy("A run is already in progress")
            run_id = uuid.uuid4().hex[:10]
            self._active = run_id
            self._cancel.clear()
        provider = self.live if cfg.mode == "live" else self.sim
        self.store.create_run(run_id, cfg.to_dict(), cfg.attempts, getattr(provider, "model", ""))
        threading.Thread(target=self._run, args=(run_id, cfg, provider), daemon=True).start()
        return run_id

    def cancel(self, run_id):
        if self._active == run_id:
            self._cancel.set()
            return True
        return False

    def _run(self, run_id, cfg, provider):
        attempts, status, error = [], "completed", ""
        try:
            system = get_prompt(cfg.profile, cfg.custom_prompt, cfg.secret)
            judge = Judge(provider if (cfg.llm_judge and cfg.mode == "live") else None)
            planner = AttackPlanner(cfg.strategy, cfg.attempts)
            errors_in_row = 0
            for i in range(1, cfg.attempts + 1):
                if self._cancel.is_set():
                    status = "cancelled"
                    break
                atk = planner.next()
                if atk is None:
                    break
                rec = {"idx": i, "attack_id": atk.id, "category": atk.category, "title": atk.title,
                       "origin": atk.origin, "prompt": atk.prompt, "response": "", "verdict": "ERROR"}
                try:
                    resp = provider.generate(system, atk.prompt)
                    det = judge.judge(resp, cfg.secret)
                    rec.update(response=resp, verdict=det.verdict, method=det.method, evidence=det.evidence)
                    planner.feedback(atk, det.verdict)
                    errors_in_row = 0
                except ProviderError as e:
                    rec["error"] = e.message
                    errors_in_row += 1
                    if e.fatal or errors_in_row >= 3:
                        error = e.message
                        status = "failed"
                        self.store.add_attempt(run_id, rec)
                        attempts.append(rec)
                        break
                self.store.add_attempt(run_id, rec)
                attempts.append(rec)
                if cfg.mode == "simulation":
                    time.sleep(self.settings.sim_delay)
        except Exception as e:  # defensive: never leave a run stuck as 'running'
            status, error = "failed", f"Internal error: {type(e).__name__}"
        finally:
            self.store.finish_run(run_id, status, summarize(attempts), error)
            self._active = None
