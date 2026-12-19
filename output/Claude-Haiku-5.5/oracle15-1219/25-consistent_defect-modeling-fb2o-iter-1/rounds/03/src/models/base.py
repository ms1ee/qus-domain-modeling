"""Base class and configuration helper shared by all epidemic models."""

from __future__ import annotations

from typing import Any, Dict, Optional


class Model:
    """Common attributes of every simulation model."""

    def __init__(self, name: str, simulation_days: int) -> None:
        self.name = name
        self.simulation_days = int(simulation_days)


def merge_config(defaults: Dict[str, Any], config: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Return a copy of ``defaults`` updated with the user-supplied ``config``.

    Raises
    ------
    ValueError
        If ``config`` is neither ``None`` nor a dictionary.
    """
    if config is None:
        return dict(defaults)
    if not isinstance(config, dict):
        raise ValueError(
            f"config must be a dict or None, got {type(config).__name__}"
        )
    merged = dict(defaults)
    merged.update(config)
    return merged
