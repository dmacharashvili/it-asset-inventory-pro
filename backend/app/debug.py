"""Switchable debug printing for live demos.

Turn on with DEBUG_PRINT=true in .env (or `set DEBUG_PRINT=true` before uvicorn).
When on, every debug_print() call and every @trace-decorated function
prints to the terminal with time and function name.
"""
import functools
import inspect
from datetime import datetime

from app.config import settings


def debug_print(message: str, **values) -> None:
    """Print a debug line: [time] module.function -> message key=value ..."""
    if not settings.DEBUG_PRINT:
        return
    frame = inspect.stack()[1]
    module = inspect.getmodule(frame[0])
    where = f"{module.__name__.split('.')[-1] if module else '?'}.{frame.function}"
    extra = " ".join(f"{k}={v!r}" for k, v in values.items())
    print(f"[{datetime.now():%H:%M:%S}] {where} -> {message} {extra}".rstrip(), flush=True)


def trace(func):
    """Decorator: prints function entry (arguments) and result when DEBUG_PRINT is on."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if not settings.DEBUG_PRINT:
            return func(*args, **kwargs)
        shown = {k: v for k, v in kwargs.items() if k not in ("db", "background_tasks")}
        print(f"[{datetime.now():%H:%M:%S}] >>> {func.__module__.split('.')[-1]}.{func.__name__}({shown})", flush=True)
        result = func(*args, **kwargs)
        print(f"[{datetime.now():%H:%M:%S}] <<< {func.__name__} returned {type(result).__name__}", flush=True)
        return result

    return wrapper
