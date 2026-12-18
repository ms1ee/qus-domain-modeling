"""System-wide constants, tunable settings and JSON persistence helpers.

Geometry constants describe the 8x8 grid (800x800 units, 100x100 cells).
Tunable business parameters live in :data:`SETTINGS` and can be overridden
from a JSON configuration file via :func:`load_settings`.
"""

import json
import logging
import os
import tempfile

GRID_SIZE = 8
CELL_SIZE = 100
MAP_SIZE = GRID_SIZE * CELL_SIZE
COORD_MIN = 0
COORD_MAX = MAP_SIZE

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
SNAPSHOT_PATH = os.path.join(DATA_DIR, "snapshot.json")

# Tunable parameters. Keys may be overridden by the JSON configuration file.
SETTINGS = {
    "recruit_threshold": 300,     # funds needed to recruit a rider
    "recruit_cost": 300,          # funds consumed by one recruitment
    "order_fee": 100,             # fee credited to funds per submitted order
    "rider_speed": 10,            # default units moved per tick
    "load_penalty": 200,          # score penalty per already-queued order
    "max_ticks_per_order": 5000,  # safety cap when running an order to completion
    "street_cost": 1,             # path cost of entering a street cell
    "block_cost": 3,              # path cost of entering a block cell
}

logger = logging.getLogger("dispatch")


def load_settings(path: str = CONFIG_PATH) -> dict:
    """Load tunable settings from a JSON file into :data:`SETTINGS`.

    Unknown keys are ignored and invalid values fall back to the defaults.
    A missing or unreadable file keeps the defaults.

    Args:
        path: Location of the JSON configuration file.

    Returns:
        A copy of the effective settings dictionary.
    """
    if not os.path.exists(path):
        logger.info("No configuration file at %s; using defaults", path)
        return dict(SETTINGS)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s: %s", path, exc)
        return dict(SETTINGS)
    if not isinstance(data, dict):
        logger.warning("Configuration %s must contain a JSON object", path)
        return dict(SETTINGS)
    for key in SETTINGS:
        value = data.get(key)
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            SETTINGS[key] = value
        elif value is not None:
            logger.warning("Ignoring invalid value for setting %r", key)
    return dict(SETTINGS)


def save_json_atomic(path: str, payload: dict) -> None:
    """Write ``payload`` as JSON to ``path`` atomically.

    The data is first written to a temporary file in the same directory and
    then moved into place, so a crash never leaves a half-written file.

    Args:
        path: Destination file path.
        payload: JSON-serialisable dictionary.

    Raises:
        OSError: If the file cannot be written.
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
        os.replace(tmp_path, path)
    except OSError:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise
