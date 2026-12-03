"""Paquete de automatización orgánica para Club Spinning Studio (clubspinning.online)."""

from __future__ import annotations

__version__ = "0.1.0"


class AutomationError(Exception):
    """Error base para el paquete de automatización."""


__all__ = ["__version__", "AutomationError"]
