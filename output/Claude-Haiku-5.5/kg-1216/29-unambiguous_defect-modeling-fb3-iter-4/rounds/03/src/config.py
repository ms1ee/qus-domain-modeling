"""Configuration constants and optional JSON configuration loading.

Geometry constants describe the 800x800 map made of an 8x8 grid of
100x100 cells. Tunable parameters live in ``DEFAULTS`` and can be
overridden with a JSON file passed to :func:`load_config`.
"""

import copy
import json
import logging

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = 8

DEFAULTS = {
    "initial_funds": 10000,
    "rider_recruitment_cost": 500,
    "initial_riders": 2,
    "max_riders": 12,
    "max_orders_per_rider": 5,
    "load_penalty": 300,
    "data_file": "data/dispatch_state.json",
}

CONFIG = copy.deepcopy(DEFAULTS)


def load_config(path=None):
    """Load system parameters, optionally overriding the defaults from JSON.

    The module-level ``CONFIG`` dictionary is refreshed in place so that
    modules holding a reference to it see the new values.

    Args:
        path: Optional path to a JSON object whose keys are a subset of
            ``DEFAULTS``. ``None`` keeps the defaults.

    Returns:
        A copy of the effective configuration dictionary.
    """
    CONFIG.clear()
    CONFIG.update(copy.deepcopy(DEFAULTS))
    if path is None:
        return dict(CONFIG)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.warning("Could not read config %s (%s); using defaults.", path, exc)
        return dict(CONFIG)
    if not isinstance(data, dict):
        logger.warning("Config %s must contain a JSON object; using defaults.", path)
        return dict(CONFIG)
    for key, value in data.items():
        if key not in DEFAULTS:
            logger.warning("Unknown config key ignored: %s", key)
            continue
        if type(value) is not type(DEFAULTS[key]):
            logger.warning("Config key %s has the wrong type; ignored.", key)
            continue
        CONFIG[key] = value
    logger.info("Configuration loaded from %s", path)
    return dict(CONFIG)
