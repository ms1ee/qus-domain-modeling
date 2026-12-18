"""System configuration: defaults and optional JSON configuration file.

A file named ``config.json`` placed in the project root overrides the
defaults below. Unknown keys are ignored and invalid values fall back to the
default values.
"""

import json
import logging
import os

import globalvar

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 5000,
    "recruitment_cost": 500,
    "upkeep_per_rider_per_tick": 1,
    "max_riders": 12,
    "max_orders_per_rider": 2,
    "load_penalty": 200,
    "delivery_fee": 80,
    "rider_speed_min": 8,
    "rider_speed_max": 12,
}

CONFIG_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.json"
)


def load_config(path=None):
    """Load configuration values, merging a JSON file over the defaults.

    Args:
        path: Optional path to a JSON file. Defaults to ``CONFIG_FILE``.

    Returns:
        A dictionary containing every key of ``DEFAULT_CONFIG``.
    """
    cfg = dict(DEFAULT_CONFIG)
    path = path or CONFIG_FILE
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in DEFAULT_CONFIG:
                    value = data.get(key)
                    if isinstance(value, int) and not isinstance(value, bool):
                        cfg[key] = value
        except (OSError, ValueError) as exc:
            logger.warning("Could not read configuration %s: %s", path, exc)
    if cfg["rider_speed_min"] > cfg["rider_speed_max"]:
        cfg["rider_speed_min"], cfg["rider_speed_max"] = (
            cfg["rider_speed_max"],
            cfg["rider_speed_min"],
        )
    if cfg["rider_speed_min"] < 1:
        cfg["rider_speed_min"] = 1
    if cfg["max_riders"] < 1:
        cfg["max_riders"] = 1
    if cfg["max_orders_per_rider"] < 1:
        cfg["max_orders_per_rider"] = 1
    return cfg


def setting(key):
    """Return a configuration value from the active configuration.

    Args:
        key: Configuration key name.

    Returns:
        The configured value, or the default value if not loaded yet.
    """
    cfg = globalvar.get_value("config") or DEFAULT_CONFIG
    return cfg.get(key, DEFAULT_CONFIG[key])
