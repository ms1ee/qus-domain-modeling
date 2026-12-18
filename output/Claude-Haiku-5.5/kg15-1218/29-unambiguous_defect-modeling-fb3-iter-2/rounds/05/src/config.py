"""Configuration loading and saving (JSON-based system parameters)."""

import json
import logging
import os
from typing import Any, Dict, Mapping, Optional

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 2000,
    "recruitment_cost": 200,
    "max_riders": 10,
    "delivery_fee": 80,
}


def _merge_valid(config: Dict[str, Any], data: Mapping[str, Any]) -> Dict[str, Any]:
    """Copy valid, known keys from ``data`` into ``config`` and return it."""
    for key in DEFAULT_CONFIG:
        if key not in data:
            continue
        value = data[key]
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            config[key] = value
        else:
            logger.warning("Ignoring invalid config value for %s: %r", key, value)
    return config


def load_config(source: Any = None) -> Dict[str, Any]:
    """Load system parameters from a dict or a JSON file, falling back to defaults.

    Args:
        source: ``None`` (defaults), a mapping of parameter overrides, or a
            path to a JSON file containing a JSON object.

    Returns:
        A dictionary containing every key of DEFAULT_CONFIG.
    """
    config: Dict[str, Any] = dict(DEFAULT_CONFIG)
    if source is None:
        return config
    if isinstance(source, Mapping):
        return _merge_valid(config, source)
    try:
        if not source or not os.path.exists(source):
            logger.warning("Config file %s not found; using defaults.", source)
            return config
        with open(source, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, TypeError, ValueError) as exc:
        logger.warning("Could not read config %r (%s); using defaults.", source, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("Config %s must contain a JSON object; using defaults.", source)
        return config
    return _merge_valid(config, data)


def save_config(path: str, config: Dict[str, Any]) -> None:
    """Write configuration values to ``path`` as JSON.

    Args:
        path: Destination file path.
        config: Configuration dictionary to persist.
    """
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(config, fh, indent=2)
