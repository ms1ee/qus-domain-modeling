"""System-wide constants and configuration loading.

This module has no dependencies on other project modules so that every
other module can import it safely.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, fields
from typing import Optional

logger = logging.getLogger(__name__)

# Map geometry
MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8

# Economy and recruitment
INITIAL_FUNDS = 1000
RECRUITMENT_COST = 300
RECRUITMENT_THRESHOLD = 300

# Rider defaults
DEFAULT_RIDER_SPEED = 10
INITIAL_RIDER_X = 435
INITIAL_RIDER_Y = 385

# Assignment load balancing: riders holding this many orders are skipped
# when a better (less loaded) candidate exists.
MAX_QUEUED_ORDERS = 2

# Interactive prompt retries for coordinate entry
MAX_PROMPT_ATTEMPTS = 3

DEFAULT_STATE_FILE = "dispatch_state.json"


@dataclass
class Configuration:
    """Tunable system parameters.

    Attributes:
        initial_funds: Starting system funds.
        recruitment_cost: Funds deducted per recruited rider.
        recruitment_threshold: Minimum funds required to recruit.
        default_rider_speed: Units moved per tick by a new rider.
    """

    initial_funds: int = INITIAL_FUNDS
    recruitment_cost: int = RECRUITMENT_COST
    recruitment_threshold: int = RECRUITMENT_THRESHOLD
    default_rider_speed: int = DEFAULT_RIDER_SPEED


def load_configuration(path: Optional[str] = None) -> Configuration:
    """Load configuration values from a JSON file.

    The file may either be a flat object or contain a "system" object.
    Missing or invalid entries fall back to the defaults. Unreadable files
    are logged and the defaults are returned.

    Args:
        path: Path to the JSON configuration file, or None for defaults.

    Returns:
        A Configuration instance.
    """
    config = Configuration()
    if not path:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration '%s': %s. Using defaults.", path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("Configuration '%s' must contain a JSON object. Using defaults.", path)
        return config
    section = data.get("system", data)
    if not isinstance(section, dict):
        logger.warning("Configuration 'system' section is invalid. Using defaults.")
        return config
    for field in fields(Configuration):
        value = section.get(field.name)
        if isinstance(value, int) and not isinstance(value, bool):
            setattr(config, field.name, value)
        elif value is not None:
            logger.warning("Ignoring non-integer configuration value for '%s'.", field.name)
    if config.default_rider_speed <= 0:
        logger.warning("default_rider_speed must be positive; using default.")
        config.default_rider_speed = DEFAULT_RIDER_SPEED
    return config
