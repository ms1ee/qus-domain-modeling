"""System parameters and optional JSON configuration loading.

The module keeps a module-level ``SETTINGS`` dictionary that other modules
read at runtime. ``load_config`` updates that dictionary in place, so every
importer sees the same values.
"""

import json
import logging
import os

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config.json")
)

DEFAULT_SETTINGS = {
    "initial_funds": 5000,
    "recruitment_cost": 500,
    "max_riders": 15,
    "rider_speed": 20,
    "load_penalty": 150,
    "log_level": "WARNING",
}

SETTINGS = dict(DEFAULT_SETTINGS)


def load_config(path=None):
    """Load system parameters from a JSON file.

    Unknown keys and values of the wrong type are ignored with a warning.
    If the file does not exist, the built-in defaults are used.

    Args:
        path: Optional path to a JSON configuration file. Defaults to
            ``config.json`` in the project root.

    Returns:
        dict: A copy of the effective settings after loading.
    """
    target = path or DEFAULT_CONFIG_PATH
    SETTINGS.clear()
    SETTINGS.update(DEFAULT_SETTINGS)

    if not os.path.isfile(target):
        return dict(SETTINGS)

    try:
        with open(target, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.warning("Could not read configuration '%s': %s", target, exc)
        return dict(SETTINGS)

    if not isinstance(data, dict):
        logger.warning("Configuration '%s' must contain a JSON object", target)
        return dict(SETTINGS)

    for key, value in data.items():
        if key not in DEFAULT_SETTINGS:
            logger.warning("Ignoring unknown configuration key '%s'", key)
            continue
        expected_type = type(DEFAULT_SETTINGS[key])
        if isinstance(value, expected_type):
            SETTINGS[key] = value
        else:
            logger.warning("Configuration key '%s' has the wrong type", key)

    return dict(SETTINGS)
