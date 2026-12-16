"""Shared exception types."""
from __future__ import annotations


class ProviderError(Exception):
    """An LLM provider call failed.

    fatal=True means retrying cannot help (bad key, daily quota, retired model).
    """

    def __init__(self, message, fatal=False, kind="error", status=None, retry_after=None):
        super().__init__(message)
        self.message = message
        self.fatal = fatal
        self.kind = kind
        self.status = status
        self.retry_after = retry_after


class Busy(Exception):
    """Another run is already active."""


class ConfigError(Exception):
    """Invalid user-supplied configuration."""
