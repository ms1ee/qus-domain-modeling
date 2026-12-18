"""Configuration loading and JSON persistence helpers.

System parameters are read from an optional JSON configuration file.  Missing
or malformed files fall back to the defaults below.  Snapshots of riders,
orders and funds can be written to JSON for later inspection.
"""

import json
import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "starting_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
    "rider_speed": 10,
    "max_ticks_per_order": 5000,
    "snapshot_file": "dispatch_snapshot.json",
}


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load system parameters from a JSON file, merged over the defaults.

    Args:
        path: Path to a JSON file containing a single object.  ``None`` means
            that only the defaults are used.

    Returns:
        A new dictionary containing every key from ``DEFAULT_CONFIG``.
    """
    settings: Dict[str, Any] = dict(DEFAULT_CONFIG)
    if path is None:
        return settings

    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.warning("Config file %s not found; using defaults.", path)
        return settings
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s (%s); using defaults.", path, exc)
        return settings

    if not isinstance(data, dict):
        logger.warning("Config %s must contain a JSON object; using defaults.", path)
        return settings

    for key, default in DEFAULT_CONFIG.items():
        if key not in data:
            continue
        try:
            if isinstance(default, int):
                settings[key] = int(data[key])
            else:
                settings[key] = str(data[key])
        except (TypeError, ValueError):
            logger.warning("Invalid value for config key %r; keeping default.", key)
    return settings


def save_snapshot(path: str, data: Dict[str, Any]) -> None:
    """Write ``data`` as pretty-printed JSON to ``path`` atomically.

    Args:
        path: Destination file path.
        data: JSON-serialisable dictionary to write.

    Raises:
        OSError: If the file cannot be written.
    """
    tmp_path = f"{path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    os.replace(tmp_path, path)
    logger.info("Snapshot written to %s", path)
