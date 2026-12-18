"""Central configuration for the food delivery dispatch simulator.

Holds the default system parameters and helpers to load and save them as a
JSON configuration file. All other modules read their constants from CONFIG.
"""

from __future__ import annotations

import json
import logging

LOGGER = logging.getLogger("dispatch")

CONFIG: dict[str, int] = {
    "map_size": 800,
    "cell_size": 100,
    "grid_dimension": 8,
    "initial_funds": 1000,
    "recruitment_cost": 100,
    "delivery_fee": 30,
    "min_speed": 15,
    "max_speed": 25,
    "max_orders_per_rider": 3,
    "load_penalty": 10,
    "max_step_ticks": 1000,
}


def get_config(key: str) -> int:
    """Return a single configuration value.

    Args:
        key: Name of the configuration parameter.

    Returns:
        The integer value stored under ``key``.

    Raises:
        KeyError: If the key is unknown.
    """
    return CONFIG[key]


def validate_config() -> None:
    """Check that the current configuration is internally consistent.

    Raises:
        ValueError: If the grid geometry or speed range is invalid.
    """
    if CONFIG["cell_size"] * CONFIG["grid_dimension"] != CONFIG["map_size"]:
        raise ValueError("cell_size * grid_dimension must equal map_size")
    if CONFIG["min_speed"] <= 0 or CONFIG["min_speed"] > CONFIG["max_speed"]:
        raise ValueError("speed range is invalid")
    if CONFIG["max_orders_per_rider"] < 1:
        raise ValueError("max_orders_per_rider must be at least 1")


def load_config(path: str) -> dict[str, int]:
    """Load system parameters from a JSON file and apply them.

    The file may either be a flat object or contain a ``"system"`` object.
    Unknown keys are ignored with a warning; non-integer values are rejected.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        A copy of the effective configuration after applying the file.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the content is malformed or inconsistent.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    section = data.get("system", data)
    if not isinstance(section, dict):
        raise ValueError("'system' section must be a JSON object")
    for key, value in section.items():
        if key not in CONFIG:
            LOGGER.warning("Ignoring unknown configuration key: %s", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"configuration key '{key}' must be an integer")
        CONFIG[key] = value
    validate_config()
    LOGGER.info("Configuration loaded from %s", path)
    return dict(CONFIG)


def save_config(path: str) -> None:
    """Write the current configuration to a JSON file.

    Args:
        path: Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"system": CONFIG}, handle, indent=2)
    LOGGER.info("Configuration saved to %s", path)
