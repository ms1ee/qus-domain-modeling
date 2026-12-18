"""System-wide configuration: default parameters and optional JSON overrides.

Parameters can be overridden by supplying a JSON file whose keys match
``DEFAULT_SETTINGS``. Unknown keys and values of the wrong type are ignored
with a warning, so a damaged configuration file never prevents startup.
"""

import json
import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

DEFAULT_SETTINGS: Dict[str, Any] = {
    "map_size": 800,            # map side length in units (0..800)
    "cell_size": 100,           # grid cell side length in units
    "initial_funds": 1000,      # starting system funds
    "recruit_cost": 200,        # cost deducted for each recruited rider
    "delivery_fee": 50,         # revenue credited on each completed delivery
    "operational_cost": 10,     # operating cost charged per delivery
    "max_riders": 20,           # upper bound on the number of riders
    "max_orders_per_rider": 3,  # load limit per rider for assignment
    "load_penalty": 100,        # distance penalty per already-assigned order
    "base_speed": 10,           # minimum rider speed in units per tick
    "speed_step": 5,            # speed increment between rider speed classes
    "state_file": "dispatch_state.json",  # where the state is saved on exit
    "log_level": "WARNING",     # logging level name
}

SETTINGS: Dict[str, Any] = dict(DEFAULT_SETTINGS)


def setting(key: str) -> Any:
    """Return the current value of a configuration parameter.

    Args:
        key: Name of the parameter, one of ``DEFAULT_SETTINGS``.

    Returns:
        The current value of the parameter.
    """
    return SETTINGS[key]


def load_settings(path: Optional[str] = None) -> Dict[str, Any]:
    """Reset settings to defaults and apply overrides from a JSON file.

    Args:
        path: Optional path to a JSON object with setting overrides.

    Returns:
        The active settings dictionary.
    """
    SETTINGS.clear()
    SETTINGS.update(DEFAULT_SETTINGS)
    if path is None:
        return SETTINGS
    if not os.path.isfile(path):
        logger.warning("Configuration file %s not found; using defaults.", path)
        return SETTINGS
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s (%s); using defaults.", path, exc)
        return SETTINGS
    if not isinstance(data, dict):
        logger.warning("Configuration %s must contain a JSON object; using defaults.", path)
        return SETTINGS
    for key, value in data.items():
        if key not in DEFAULT_SETTINGS:
            logger.warning("Ignoring unknown setting %r.", key)
            continue
        expected = type(DEFAULT_SETTINGS[key])
        if not isinstance(value, expected) or isinstance(value, bool) != (expected is bool):
            logger.warning("Setting %r has the wrong type; keeping default.", key)
            continue
        SETTINGS[key] = value
    cell = SETTINGS["cell_size"]
    size = SETTINGS["map_size"]
    if cell <= 0 or size <= 0 or size % cell != 0:
        logger.warning("map_size must be a positive multiple of cell_size; restoring defaults.")
        SETTINGS["map_size"] = DEFAULT_SETTINGS["map_size"]
        SETTINGS["cell_size"] = DEFAULT_SETTINGS["cell_size"]
    return SETTINGS
