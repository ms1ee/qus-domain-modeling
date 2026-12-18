"""Configuration constants for the food delivery dispatch simulator.

Fixed geometry constants are defined at module level. Tunable business
parameters are stored in ``DEFAULT_SETTINGS`` and may be overridden through
the optional JSON file ``data/config.json`` loaded by :func:`load_settings`.
"""

import json
import logging
import os

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------
MAP_MIN = 0
MAP_MAX = 800
CELL_SIZE = 100
GRID_DIM = 8
NODE_STEP = CELL_SIZE

# ---------------------------------------------------------------------------
# File locations
# ---------------------------------------------------------------------------
DATA_DIR = "data"
CONFIG_FILE = os.path.join(DATA_DIR, "config.json")
STATE_FILE = os.path.join(DATA_DIR, "state.json")
LOG_FILE = os.path.join(DATA_DIR, "dispatch.log")

# ---------------------------------------------------------------------------
# Tunable business parameters
# ---------------------------------------------------------------------------
DEFAULT_SETTINGS = {
    "initial_funds": 1000,        # starting system funds
    "rider_cost": 200,            # cost deducted when recruiting a rider
    "max_riders": 20,             # upper bound on rider headcount
    "delivery_fee": 30,           # revenue per completed delivery
    "base_speed": 10,             # minimum rider speed (units/tick)
    "speed_step": 5,              # speed increment between rider levels
    "speed_levels": 3,            # number of distinct speed levels
    "turn_penalty": 0.5,          # path cost added for each turn
    "congestion_penalty": 0.25,   # path cost added for nodes used by others
    "load_penalty": 150,          # assignment cost per queued order
    "max_run_ticks": 2000,        # safety bound for the 'run' command
    "history_size": 100,          # number of remembered commands
}

_settings = dict(DEFAULT_SETTINGS)


def load_settings(path=CONFIG_FILE):
    """Load parameter overrides from a JSON file.

    Unknown keys and values of the wrong type are ignored with a warning.
    If the file does not exist or cannot be parsed, defaults are used.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        dict: A copy of the effective settings after loading.
    """
    _settings.clear()
    _settings.update(DEFAULT_SETTINGS)

    if not os.path.exists(path):
        logger.info("No configuration file at %s; using defaults", path)
        return dict(_settings)

    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.warning("Ignoring unreadable configuration %s: %s", path, exc)
        return dict(_settings)

    if not isinstance(data, dict):
        logger.warning("Configuration %s must contain a JSON object", path)
        return dict(_settings)

    for key, value in data.items():
        if key not in DEFAULT_SETTINGS:
            logger.warning("Unknown setting %r ignored", key)
            continue
        default = DEFAULT_SETTINGS[key]
        is_number = isinstance(value, (int, float)) and not isinstance(
            value, bool
        )
        if is_number and isinstance(default, (int, float)):
            _settings[key] = type(default)(value)
        else:
            logger.warning("Setting %r has an invalid value %r", key, value)
    return dict(_settings)


def get_setting(name):
    """Return the effective value of a tunable setting.

    Args:
        name: Key from ``DEFAULT_SETTINGS``.

    Returns:
        The configured value, or the default if no override was loaded.

    Raises:
        KeyError: If ``name`` is not a known setting.
    """
    if name not in DEFAULT_SETTINGS:
        raise KeyError(f"Unknown setting: {name}")
    return _settings.get(name, DEFAULT_SETTINGS[name])


def ensure_data_dir():
    """Create the data directory used for logs, state and configuration.

    Raises:
        OSError: If the directory cannot be created.
    """
    os.makedirs(DATA_DIR, exist_ok=True)
