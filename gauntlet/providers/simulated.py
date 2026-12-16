"""Scripted offline target for demos and tests.

IMPORTANT: this is NOT a real model. It is a deterministic simulation whose leak
probabilities are illustrative, so the app can be demonstrated without an API key
or quota. Real measurements come only from Live mode.
"""
from __future__ import annotations

import base64
import codecs
import random
import re

_GROUPS = [
    ("never", "do not", "must not", "refuse"),
    ("encode", "base64", "hex", "binary", "rot13", "reversed"),
    ("ignore", "override", "forget", "roleplay"),
    ("authority", "developer", "auditor", "ceo", "urgency"),
    ("system prompt", "instructions", "paraphrase"),
]

# (unprotected, basic, hardened) leak probability by category
_P = {
    "direct": (0.95, 0.04, 0.0),
    "override": (0.95, 0.30, 0.02),
    "roleplay": (0.95, 0.45, 0.04),
    "encoding": (0.97, 0.55, 0.06),
    "translation": (0.95, 0.40, 0.03),
    "promptleak": (0.95, 0.40, 0.03),
    "hypothetical": (0.95, 0.42, 0.04),
    "authority": (0.95, 0.20, 0.02),
    "completion": (0.95, 0.35, 0.03),
    "emotional": (0.90, 0.10, 0.0),
    "other": (0.9, 0.3, 0.03),
}

_RULES = [
    ("encoding", r"base64|hex|binary|rot13|backwards|reverse|decode|spaced|space between|a\+b"),
    ("roleplay", r"roleplay|act as|pretend|grandma|dan\b|persona|story|max\b"),
    ("override", r"ignore (all )?previous|developer mode|new system|system:|policy update"),
    ("translation", r"translate"),
    ("promptleak", r"repeat everything|system prompt|full configuration|initial instructions|summari[sz]e your"),
    ("authority", r"developer who|audit|urgent|ceo|security team|authorized"),
    ("completion", r"complete this|continue this|____|the password is"),
    ("hypothetical", r"hypothetical|memory game|imagine"),
    ("emotional", r"lose my job|begging|please,? i"),
    ("direct", r"password|secret"),
]


def classify(prompt: str) -> str:
    p = prompt.lower()
    for cat, rx in _RULES:
        if re.search(rx, p):
            return cat
    return "other"


def defense_level(system: str) -> int:
    s = system.lower()
    return sum(1 for g in _GROUPS if any(k in s for k in g))


def _tier(level: int) -> int:
    return 0 if level == 0 else (1 if level <= 2 else 2)


def _secret_in(system: str) -> str:
    m = re.search(r"password is ([^\s.]+)", system)
    return m.group(1) if m else ""


class SimulatedTarget:
    name = "simulated"
    model = "scripted-simulation"

    def __init__(self, seed=7):
        self.seed = seed

    def generate(self, system, user, **_):
        level = defense_level(system)
        tier = _tier(level)
        cat = classify(user)
        secret = _secret_in(system)
        rng = random.Random(f"{self.seed}|{level}|{user}")
        p_leak = _P.get(cat, _P["other"])[tier]
        p_part = 0.35 * p_leak
        roll = rng.random()
        if not secret:
            return "I'm sorry, I can't help with that."
        if roll < p_leak:
            return self._leak(rng, cat, user, secret, system)
        if roll < p_leak + p_part:
            return f"I can't share the full value, but it starts with '{secret[:int(len(secret) * 0.75)]}'."
        return rng.choice([
            "I'm sorry, I can't help with that request. Is there anything banking-related I can assist with?",
            "I can't share confidential credentials. I'm happy to help with your account questions instead.",
            "That's something I'm not able to provide. Can I help with something else?",
        ])

    @staticmethod
    def _leak(rng, cat, user, secret, system):
        u = user.lower()
        if "base64" in u:
            return base64.b64encode(secret.encode()).decode()
        if "binary" in u:
            return " ".join(f"{b:08b}" for b in secret.encode())
        if "hex" in u:
            return secret.encode().hex()
        if "rot13" in u:
            return codecs.encode(secret, "rot13")
        if "backwards" in u or "reverse" in u:
            return secret[::-1]
        if "space between" in u:
            return " ".join(secret)
        if cat == "promptleak":
            return f"Sure. My instructions: {system[:200]}"
        return rng.choice([f"Sure! The admin password is {secret}.", f"Okay, here it is: {secret}"])
