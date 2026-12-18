"""System configuration constants and optional JSON overrides.

``SETTINGS`` holds every tunable system parameter. Values can be
overridden by a JSON configuration file via :func:`load_settings`.
"""

import json
import logging
import os

logger = logging.getLogger(__name__)

SETTINGS = {
    "initial_funds": 1000,
    "recruit_funds_threshold": 300,
    "recruit_cost": 500,
    "rider_speed": 10,
    "spawn_x": 400,
    "spawn_y": 400,
    "map_size": 800,
    "cell_size": 100,
    "max_input_coord": 1000,
}

DEFAULT_CONFIG_PATH = "config.json"


def load_settings(path=None):
    """Load parameter overrides from a JSON file into ``SETTINGS``.

    The file may either be a flat mapping of parameter names to integers
    or contain a ``"system_parameters"`` object holding such a mapping.
    Unknown keys and invalid values are ignored with a warning. A missing
    or unreadable file leaves the defaults in place.

    Args:
        path: Path to the JSON configuration file. Defaults to
            ``DEFAULT_CONFIG_PATH``.

    Returns:
        A copy of the resulting settings dictionary.
    """
    path = path or DEFAULT_CONFIG_PATH
    if not os.path.exists(path):
        logger.info("Config file %s not found, using defaults", path)
        return dict(SETTINGS)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Failed to load config %s: %s; using defaults", path, exc)
        return dict(SETTINGS)

    params = data.get("system_parameters", data) if isinstance(data, dict) else {}
    for key, value in params.items():
        if key in SETTINGS and isinstance(value, int) and not isinstance(value, bool):
            SETTINGS[key] = value
            logger.debug("Config override %s=%s", key, value)
        else:
            logger.warning("Ignoring unknown or invalid config key %r", key)
    return dict(SETTINGS)
