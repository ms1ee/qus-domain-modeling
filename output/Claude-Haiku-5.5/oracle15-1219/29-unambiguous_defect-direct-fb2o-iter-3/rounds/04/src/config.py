"""System-wide configuration constants and JSON persistence helpers.

This module holds the fixed map geometry, the tunable business parameters
(initial funds, recruitment cost, delivery fee, and so on), and helpers that
load settings from and save state to JSON files.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, Optional

LOGGER = logging.getLogger("dispatch")

# Map geometry: an 800x800 coordinate system split into an 8x8 grid of
# 100x100 cells. Streets run along lines where x or y is a multiple of 100.
# Points where both coordinates are multiples of 100 are locations
# (restaurants/customers and street intersections); all other points on a
# street are road points where riders may be placed.
MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = MAP_SIZE // CELL_SIZE  # 8 cells per side
RENDER_STEP = CELL_SIZE // 2  # ASCII map resolution (50 units per character)

# Rider speed in units per tick. A single value of 10 gives 10 ticks per block.
SPEED_CHOICES = (10,)

# Tunable business parameters. They may be overridden by a JSON config file.
SETTINGS: Dict[str, int] = {
    "initial_funds": 5000,
    "rider_cost": 1000,
    "delivery_fee": 300,
    "max_riders": 20,
    "load_penalty": 100,
}

DEFAULT_CONFIG_PATH = os.path.join("data", "config.json")
DEFAULT_STATE_PATH = os.path.join("data", "state.json")
LOG_PATH = os.path.join("logs", "dispatch.log")


def load_config(path: str = DEFAULT_CONFIG_PATH) -> Dict[str, int]:
    """Load system parameters from a JSON file and merge them into SETTINGS.

    Only known integer keys are accepted. A missing or malformed file keeps
    the built-in defaults and logs a warning.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        A copy of the effective settings dictionary.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return dict(SETTINGS)
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.warning("Could not read config %s: %s", path, exc)
        return dict(SETTINGS)

    if isinstance(data, dict):
        for key in list(SETTINGS):
            value = data.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                SETTINGS[key] = value
    else:
        LOGGER.warning("Config %s must contain a JSON object", path)
    return dict(SETTINGS)


def save_state(path: str, state: Dict[str, Any]) -> None:
    """Persist a state dictionary to a JSON file atomically.

    Args:
        path: Destination file path.
        state: JSON-serialisable dictionary to write.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(state, handle, indent=2)
    os.replace(tmp_path, path)


def load_state(path: str = DEFAULT_STATE_PATH) -> Optional[Dict[str, Any]]:
    """Read a previously saved state file.

    Args:
        path: Path to the state JSON file.

    Returns:
        The decoded dictionary, or None if the file is missing or invalid.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.warning("Could not load state %s: %s", path, exc)
        return None
    return data if isinstance(data, dict) else None
