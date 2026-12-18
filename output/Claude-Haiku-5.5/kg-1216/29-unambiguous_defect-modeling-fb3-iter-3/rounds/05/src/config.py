"""System configuration loading and defaults.

Parameters can be customised with a JSON file (``config.json`` in the project
root by default). Missing or malformed files fall back to the defaults.
"""

import json
import logging
import os
from typing import Any, Dict

logger = logging.getLogger("dispatch.config")

DEFAULT_CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "config.json"
)


class Configuration:
    """System parameters.

    Attributes:
        file_path: Path the configuration was loaded from.
        initial_funds: Starting system funds.
        rider_speed: Rider speed in units per tick.
        recruitment_cost: Funds deducted per recruited rider.
        max_riders: Upper bound on concurrently existing riders.
    """

    def __init__(
        self,
        file_path: str = DEFAULT_CONFIG_PATH,
        initial_funds: int = 10000,
        rider_speed: int = 10,
        recruitment_cost: int = 500,
        max_riders: int = 20,
    ) -> None:
        """Create a configuration object with the given values."""
        self.file_path = file_path
        self.initial_funds = int(initial_funds)
        self.rider_speed = max(1, int(rider_speed))
        self.recruitment_cost = max(0, int(recruitment_cost))
        self.max_riders = max(1, int(max_riders))

    @classmethod
    def load(cls, path: str) -> "Configuration":
        """Load configuration from a JSON file.

        Args:
            path: JSON file path.

        Returns:
            A Configuration. Defaults are used for any missing or invalid entry.
        """
        defaults = cls(file_path=path)
        if not os.path.exists(path):
            return defaults
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data: Dict[str, Any] = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Could not read configuration %s: %s", path, exc)
            return defaults
        try:
            return cls(
                file_path=path,
                initial_funds=data.get("initial_funds", defaults.initial_funds),
                rider_speed=data.get("rider_speed", defaults.rider_speed),
                recruitment_cost=data.get("recruitment_cost", defaults.recruitment_cost),
                max_riders=data.get("max_riders", defaults.max_riders),
            )
        except (TypeError, ValueError) as exc:
            logger.warning("Invalid configuration values in %s: %s", path, exc)
            return defaults

    @classmethod
    def load_default(cls) -> "Configuration":
        """Load the configuration from the default project location."""
        return cls.load(DEFAULT_CONFIG_PATH)

    def to_dict(self) -> Dict[str, Any]:
        """Return the configuration as a JSON-serialisable dictionary."""
        return {
            "initial_funds": self.initial_funds,
            "rider_speed": self.rider_speed,
            "recruitment_cost": self.recruitment_cost,
            "max_riders": self.max_riders,
        }
