"""Optional Langfuse tracing for every OpenAI call (see .claude/skills/langfuse).

Active only when LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY are set (environment or the repo-root
.env) and the `langfuse` package is installed. Otherwise every helper is a no-op, so tests, replay
and offline runs behave exactly as before.

    LANGFUSE_PUBLIC_KEY=pk-lf-...
    LANGFUSE_SECRET_KEY=sk-lf-...
    LANGFUSE_BASE_URL=https://cloud.langfuse.com   # EU; or a self-hosted URL

Never put API keys, tokens or whole file contents into trace input; pass only what explains the call.
"""
from __future__ import annotations

import contextlib
import os
import pathlib
from typing import Any, Iterator

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_KEYS = ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_BASE_URL", "LANGFUSE_HOST", "LANGFUSE_TRACING_ENVIRONMENT")
_state: dict[str, Any] = {}


def _load_env() -> None:
    """Pick up LANGFUSE_* from the repo-root .env without overriding the environment."""
    env = _ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if sep and key in _KEYS and value and key not in os.environ:
            os.environ[key] = value


def enabled() -> bool:
    if "enabled" not in _state:
        _load_env()
        ok = bool(os.environ.get("LANGFUSE_PUBLIC_KEY") and os.environ.get("LANGFUSE_SECRET_KEY"))
        if ok:
            try:
                import langfuse  # noqa: F401
            except ImportError:
                ok = False
        _state["enabled"] = ok
    return _state["enabled"]


class _Noop:
    def update(self, **_: Any) -> None:
        pass


@contextlib.contextmanager
def generation(name: str, *, model: str, input: Any, metadata: dict[str, Any] | None = None) -> Iterator[Any]:
    """A Langfuse generation around one model call; update it with output and usage_details."""
    if not enabled():
        yield _Noop()
        return
    from langfuse import get_client

    with get_client().start_as_current_observation(as_type="generation", name=name, model=model,
                                                     input=input, metadata=metadata or {}) as gen:
        yield gen


def openai_class():
    """The OpenAI client class: Langfuse's drop-in wrapper when tracing is on, else the plain SDK."""
    if enabled():
        from langfuse.openai import OpenAI
    else:
        from openai import OpenAI
    return OpenAI


def flush() -> None:
    """Send queued traces; call before a short-lived script exits."""
    if enabled():
        from langfuse import get_client

        get_client().flush()
