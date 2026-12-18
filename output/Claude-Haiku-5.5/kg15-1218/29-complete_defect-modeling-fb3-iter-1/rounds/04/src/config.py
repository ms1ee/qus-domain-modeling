"""System parameter configuration.

Parameters can be overridden by a JSON configuration file passed to
``load_config``. Only keys that exist in ``DEFAULT_CONFIG`` and have the
same type as their default are accepted; everything else is ignored.
"""

import json
import logging
from typing import Any, Dict

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "map_size": 800,            # Map is map_size x map_size units
    "cell_size": 100,           # Each grid cell is cell_size x cell_size units
    "grid_dim": 8,              # Grid is grid_dim x grid_dim cells
    "rider_speed": 10,          # Units moved per tick
    "recruit_threshold": 300,   # Funds needed to recruit one rider (deducted)
    "initial_funds": 300,       # Funds available at system startup
    "delivery_fee": 150,        # Income per completed delivery
    "load_penalty": 300,        # Assignment score penalty per active order
    "avoid_conflicts": True,    # Let path planner avoid occupied corners
}

_config: Dict[str, Any] = dict(DEFAULT_CONFIG)


def load_config(path: str) -> Dict[str, Any]:
    """Load parameter overrides from a JSON file.

    Invalid files are logged and ignored so the defaults remain in effect.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        A copy of the active configuration after loading.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not load configuration '%s': %s", path, exc)
        return as_dict()

    if not isinstance(data, dict):
        logger.error("Configuration file '%s' must contain a JSON object", path)
        return as_dict()

    for key, default in DEFAULT_CONFIG.items():
        if key not in data:
            continue
        value = data[key]
        if type(value) is type(default):
            _config[key] = value
        else:
            logger.warning("Ignoring config key '%s': wrong type", key)
    logger.info("Configuration loaded from %s", path)
    return as_dict()


def get(key: str) -> Any:
    """Return the value of a configuration parameter.

    Args:
        key: Parameter name, one of ``DEFAULT_CONFIG``.

    Returns:
        The active value of the parameter.

    Raises:
        KeyError: If the parameter name is unknown.
    """
    return _config[key]


def as_dict() -> Dict[str, Any]:
    """Return a copy of the active configuration."""
    return dict(_config)
