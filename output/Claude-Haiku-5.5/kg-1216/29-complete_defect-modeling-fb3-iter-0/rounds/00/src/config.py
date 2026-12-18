"""System configuration defaults and loading helpers.

Parameters can be overridden by a JSON configuration file. Unknown keys
are ignored with a warning, and unreadable files fall back to defaults.
"""

import json
import logging
import os
from copy import deepcopy
from typing import Any, Dict, Optional

from globalvar import get_value, set_value

LOGGER = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "map_size": 800,              # Map width/height in coordinate units
    "cell_size": 100,             # Size of one grid cell in units
    "grid_size": 8,               # Number of cells per row/column
    "recruit_threshold": 300,     # Funds required to recruit a rider
    "recruit_cost": 300,          # Funds spent when a rider is recruited
    "order_fee": 100,             # Funds earned for each accepted order
    "delivery_cost_per_cell": 20,  # Funds spent per cell of delivered distance
    "rider_speed": 100,           # Movement in units per tick
    "rider_spawn": [50, 50],      # Initial rider position (a cell centre)
}


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load configuration defaults, applying overrides from a JSON file.

    Args:
        path: Optional path to a JSON file containing parameter overrides.

    Returns:
        The effective configuration dictionary (also stored globally).
    """
    cfg = deepcopy(DEFAULT_CONFIG)
    if path and os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key, value in data.items():
                    if key in cfg:
                        cfg[key] = value
                    else:
                        LOGGER.warning("Ignoring unknown config key: %s", key)
            else:
                LOGGER.error("Config file %s must contain a JSON object", path)
        except (OSError, json.JSONDecodeError) as exc:
            LOGGER.error("Failed to load config %s: %s; using defaults", path, exc)
    set_value("config", cfg)
    return cfg


def get_config(key: str) -> Any:
    """Return a configuration value, falling back to defaults.

    Args:
        key: Configuration parameter name.

    Returns:
        The configured value for ``key``.
    """
    cfg = get_value("config") or DEFAULT_CONFIG
    return cfg[key]
