"""System configuration loaded from an optional JSON file.

All tunable parameters live in :data:`CONFIG`. Values from a JSON file
(``config.json`` by default) override the defaults in
:data:`DEFAULT_CONFIG`.
"""

import json
import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "rider_speed": 50,               # units per tick
    "order_fee": 100,                # funds credited per order received
    "rider_hiring_threshold": 300,   # funds needed to recruit a rider
    "rider_hiring_cost": 300,        # funds spent per recruited rider
    "initial_funds": 0,
    "load_penalty": 200,             # assignment score penalty per queued order
    "max_ticks_per_command": 10000,
    "log_level": "WARNING",
    "log_file": "dispatch.log",
    "state_file": "simulation_state.json",
}

CONFIG: Dict[str, Any] = dict(DEFAULT_CONFIG)


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load parameters from a JSON file into :data:`CONFIG`.

    Missing files are ignored and the defaults are kept. Unknown keys are
    logged and skipped.

    Args:
        path: Path to a JSON file containing a JSON object.

    Returns:
        The updated global configuration dictionary.

    Raises:
        ValueError: If the file content is not a JSON object or a value has
            an invalid type or range.
    """
    if path is None or not os.path.exists(path):
        return CONFIG
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("Configuration file must contain a JSON object.")
    for key, value in data.items():
        if key not in DEFAULT_CONFIG:
            logger.warning("Ignoring unknown configuration key '%s'", key)
            continue
        expected_type = type(DEFAULT_CONFIG[key])
        try:
            CONFIG[key] = expected_type(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"Invalid value for configuration key '{key}': {value!r}"
            ) from exc
    if CONFIG["rider_speed"] <= 0:
        raise ValueError("rider_speed must be a positive integer.")
    return CONFIG
