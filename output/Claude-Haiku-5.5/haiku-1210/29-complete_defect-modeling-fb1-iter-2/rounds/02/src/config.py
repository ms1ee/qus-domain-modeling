"""System parameters and JSON persistence for the dispatch simulator.

The configuration file is a JSON document. Its ``parameters`` object (or the
document itself) may override any key listed in ``DEFAULT_CONFIG``.
"""

import json
import logging
import os
from typing import Any, Dict

LOGGER = logging.getLogger("dispatch.config")

DEFAULT_CONFIG_PATH = "dispatch_config.json"

DEFAULT_CONFIG: Dict[str, Any] = {
    "map_size": 800,
    "cell_size": 100,
    "initial_funds": 300,
    "recruit_threshold": 300,
    "rider_cost": 300,
    "delivery_fee": 150,
    "default_speed": 50,
    "load_penalty": 100,
    "max_ticks_per_order": 10000,
    "start_position": [400, 400],
    "state_file": "dispatch_state.json",
}

# Live configuration; mutated in place by load_config().
CONFIG: Dict[str, Any] = dict(DEFAULT_CONFIG)


def load_config(path: str = DEFAULT_CONFIG_PATH) -> Dict[str, Any]:
    """Load system parameters from a JSON file into ``CONFIG``.

    Missing files are not an error; defaults remain in effect. Unknown keys
    and keys with the wrong type are ignored with a warning.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        The live configuration dictionary.
    """
    CONFIG.clear()
    CONFIG.update(DEFAULT_CONFIG)
    if not os.path.isfile(path):
        LOGGER.info("config file %s not found; using defaults", path)
        return CONFIG
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.warning("cannot read config %s: %s", path, exc)
        return CONFIG
    if not isinstance(data, dict):
        LOGGER.warning("config %s must contain a JSON object", path)
        return CONFIG
    params = data.get("parameters", data)
    if not isinstance(params, dict):
        return CONFIG
    for key, value in params.items():
        if key not in DEFAULT_CONFIG:
            LOGGER.warning("unknown config key ignored: %s", key)
            continue
        expected = type(DEFAULT_CONFIG[key])
        if not isinstance(value, expected):
            LOGGER.warning("config key %s has wrong type; ignored", key)
            continue
        CONFIG[key] = value
    return CONFIG


def save_state(path: str, payload: Dict[str, Any]) -> None:
    """Persist parameters, rider information and order history as JSON.

    Args:
        path: Destination file path.
        payload: Additional top-level sections (riders, orders, ...).

    Raises:
        OSError: If the file cannot be written.
    """
    document: Dict[str, Any] = {"parameters": dict(CONFIG)}
    document.update(payload)
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(document, handle, indent=2)
    os.replace(tmp_path, path)
