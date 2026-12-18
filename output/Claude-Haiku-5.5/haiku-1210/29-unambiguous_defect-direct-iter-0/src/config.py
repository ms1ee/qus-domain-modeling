"""System configuration parameters.

Default values are defined in ``DEFAULTS``. An optional JSON file can override
any of them through :func:`load_file`. Unknown keys are ignored.
"""

import json
import logging
from typing import Any, Dict

logger = logging.getLogger(__name__)

DEFAULTS: Dict[str, int] = {
    "initial_funds": 5000,
    "recruit_cost": 500,
    "max_riders": 20,
    "min_rider_speed": 40,
    "max_rider_speed": 80,
    "delivery_fee": 300,
    "operating_cost_per_tick": 1,
    "load_penalty": 300,
    "max_ticks_finish": 10000,
    "max_log_entries": 5000,
}

_params: Dict[str, Any] = dict(DEFAULTS)


def get(name: str) -> Any:
    """Return the current value of a configuration parameter.

    Args:
        name: Parameter name, a key of ``DEFAULTS``.

    Returns:
        The current parameter value.

    Raises:
        KeyError: If the parameter name is unknown.
    """
    return _params[name]


def load_file(path: str) -> bool:
    """Load parameter overrides from a JSON file.

    Args:
        path: Path to a JSON object mapping parameter names to integers.

    Returns:
        True if the file was read and applied, False otherwise.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration root must be a JSON object")
        for key, value in data.items():
            if key in DEFAULTS:
                _params[key] = int(value)
        logger.info("Configuration loaded from %s", path)
        return True
    except (OSError, ValueError, TypeError) as exc:
        logger.warning("Failed to load configuration %s: %s", path, exc)
        return False
