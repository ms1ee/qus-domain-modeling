"""Default system parameters and optional JSON configuration loading."""

import json
import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 300,          # starting funds (triggers first recruitment)
    "recruit_threshold": 300,      # funds required to recruit a rider
    "recruit_cost": 300,           # funds consumed by each recruitment
    "order_fee": 100,              # income per completed delivery
    "rider_speed": 10,             # units per tick
    "max_ticks_per_order": 1000,   # safety limit when running an order
    "log_file": "dispatch.log",
    "log_level": "INFO",
    "state_file": "dispatch_state.json",
}


def load_config(path: Optional[str] = None) -> dict:
    """Load system parameters from a JSON file, falling back to defaults.

    Unknown keys are ignored. Missing or malformed files produce a warning
    and the default configuration is returned.

    Args:
        path: Path to the JSON configuration file. ``None`` uses defaults.

    Returns:
        A new dictionary containing all configuration parameters.
    """
    config = dict(DEFAULT_CONFIG)
    if path is None or not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s: %s", path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("Configuration %s must contain a JSON object", path)
        return config
    for key in DEFAULT_CONFIG:
        if key in data:
            config[key] = data[key]
    return config
