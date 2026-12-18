"""System parameters and JSON configuration handling.

All tunable business parameters live in the ``PARAMS`` dictionary so that they
can be overridden from a JSON file without changing the code.
"""

import json
import logging

LOGGER = logging.getLogger("dispatch.config")

PARAMS = {
    "starting_funds": 300,     # funds available when the system starts
    "rider_cost": 300,         # funds consumed when a rider is recruited
    "recruit_threshold": 300,  # funds level that triggers automatic recruitment
    "rider_speed": 1,          # default rider speed in units per tick
    "order_fee": 100,          # income earned for each completed delivery
    "on_time_ticks": 600,      # delivery time allowed without penalty
    "late_penalty": 1,         # funds deducted per tick beyond on_time_ticks
    "load_penalty": 200,       # distance-equivalent penalty per queued order
}

DEFAULT_CONFIG_PATH = "dispatch_config.json"
MAX_TICKS_PER_COMMAND = 1000


def get_param(name):
    """Return the current value of a system parameter.

    Args:
        name: Parameter name, a key of ``PARAMS``.

    Returns:
        The integer value stored for the parameter.

    Raises:
        KeyError: If the parameter does not exist.
    """
    return PARAMS[name]


def load_config(path):
    """Load system parameters from a JSON file.

    The file may either contain the parameters directly or nest them under a
    ``"parameters"`` key (as written by ``SystemManager.save_state``). Unknown
    keys are ignored with a warning.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        A copy of the updated parameter dictionary.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or a value is not a non-negative
            integer.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("configuration root must be a JSON object")

    params = data.get("parameters", data)
    if not isinstance(params, dict):
        raise ValueError("'parameters' must be a JSON object")

    for key, value in params.items():
        if key not in PARAMS:
            LOGGER.warning("Unknown configuration parameter ignored: %s", key)
            continue
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(f"parameter '{key}' must be a non-negative integer")
        PARAMS[key] = value

    if PARAMS["rider_speed"] <= 0:
        raise ValueError("parameter 'rider_speed' must be greater than zero")

    LOGGER.info("Configuration loaded from %s", path)
    return dict(PARAMS)
