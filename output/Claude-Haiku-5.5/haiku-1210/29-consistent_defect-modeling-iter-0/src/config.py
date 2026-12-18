"""System configuration parameters.

Parameters can be overridden through a JSON file. Unknown keys and values
with the wrong type are ignored so that a damaged file never prevents the
program from starting.
"""

import json
import logging
import os
from dataclasses import dataclass, fields
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class Config:
    """Tunable system parameters.

    Attributes:
        initial_funds: Funds available at startup.
        recruitment_threshold: Minimum funds required to recruit a rider.
        recruitment_cost: Funds deducted for each recruited rider.
        initial_rider_speed: Speed recorded for newly recruited riders
            (units per tick), kept for reference and reporting.
        rider_speed: Movement speed of riders (units per tick).
        spawn_x: X coordinate where new riders are placed.
        spawn_y: Y coordinate where new riders are placed.
        map_size: Side length of the square map in units.
        cell_size: Side length of one grid cell in units.
        coordinate_max: Maximum coordinate accepted from user input.
    """

    initial_funds: int = 1000
    recruitment_threshold: int = 300
    recruitment_cost: int = 500
    initial_rider_speed: int = 10
    rider_speed: int = 20
    spawn_x: int = 400
    spawn_y: int = 400
    map_size: int = 800
    cell_size: int = 100
    coordinate_max: int = 1000


def load_config(path: Optional[str]) -> Config:
    """Load configuration overrides from a JSON file.

    Args:
        path: Path to the JSON configuration file. A missing file or a
            ``None`` path yields the default configuration.

    Returns:
        A ``Config`` instance with defaults overridden by valid entries.
    """
    config = Config()
    if not path or not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.warning("Could not read config %s: %s; using defaults", path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("Config %s must contain a JSON object", path)
        return config
    valid_names = {field.name for field in fields(Config)}
    for key, value in data.items():
        if key not in valid_names:
            logger.warning("Ignoring unknown config key '%s'", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            logger.warning("Ignoring non-integer config value for '%s'", key)
            continue
        setattr(config, key, value)
    return config
