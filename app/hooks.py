"""Optional functions that the operator plugs in through settings.

FACE_LIVENESS_HOOK names a function, written as "package.module:function",
that /identify calls before matching. It receives the uploaded image bytes
and the Face that was picked, and returns True when the face is live.
"""
import importlib
from typing import Callable, Optional


def load_hook(spec: Optional[str], setting: str) -> Optional[Callable]:
    """Import the function named by `spec`, or return None when it is unset.

    A wrong path raises RuntimeError with a readable message, so a typo stops
    the service at startup instead of failing the first request.
    """
    if not spec:
        return None
    module_name, _, func_name = spec.strip().partition(":")
    if not module_name or not func_name:
        raise RuntimeError(f"{setting} must look like package.module:function, got {spec!r}")
    try:
        module = importlib.import_module(module_name)
    except Exception as exc:  # ImportError, or an error raised by the module itself
        raise RuntimeError(f"{setting}: could not import {module_name!r}: {exc}") from exc
    func = getattr(module, func_name, None)
    if not callable(func):
        raise RuntimeError(f"{setting}: {module_name!r} has no function named {func_name!r}")
    return func
