"""System configuration parameters with optional JSON overrides."""

from __future__ import annotations

import json
from typing import Any

PARAMS: dict[str, int] = {
    "initial_funds": 5000,        # starting system funds
    "recruit_cost": 500,          # funds deducted per recruited rider
    "order_fee": 120,             # funds earned per completed order
    "max_riders": 20,             # hard cap on recruited riders
    "max_orders_per_rider": 2,    # concurrent orders a rider may carry
    "load_penalty": 150,          # assignment score penalty per carried order
    "min_speed": 1,               # slowest rider speed (units/tick)
    "max_speed": 5,               # fastest rider speed (units/tick)
}


def load_config(path: str) -> dict[str, int]:
    """Load parameter overrides from a JSON file.

    The file may either be a flat mapping of parameter names to integers or a
    mapping with a top-level ``"parameters"`` key. Unknown keys are ignored.
    Validation happens before any value is applied, so a failed load leaves
    the current parameters unchanged.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        A copy of the updated parameter dictionary.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or contains invalid values.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data: Any = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("Configuration root must be a JSON object")
    overrides = data.get("parameters", data)
    if not isinstance(overrides, dict):
        raise ValueError("'parameters' must be a JSON object")

    pending: dict[str, int] = {}
    for key, value in overrides.items():
        if key not in PARAMS:
            continue
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"Invalid value for '{key}': {value!r}")
        pending[key] = value

    merged = dict(PARAMS)
    merged.update(pending)
    if merged["min_speed"] > merged["max_speed"]:
        raise ValueError("min_speed must not exceed max_speed")
    if merged["max_orders_per_rider"] < 1:
        raise ValueError("max_orders_per_rider must be at least 1")

    PARAMS.update(pending)
    return dict(PARAMS)


def save_config(path: str) -> None:
    """Write the current parameters to a JSON file.

    Args:
        path: Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"parameters": PARAMS}, handle, indent=2)
        handle.write("\n")
