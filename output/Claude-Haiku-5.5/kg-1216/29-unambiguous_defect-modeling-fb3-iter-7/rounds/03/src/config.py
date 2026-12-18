"""Configuration loading and saving for the dispatch simulator.

Parameters are stored in a JSON file. Missing or malformed files fall back to
the built-in defaults so that the program can always start.
"""

import json
import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = "dispatch_config.json"
DEFAULT_STATE_PATH = "dispatch_state.json"
DEFAULT_RIDER_SPEED = 10


class Configuration:
    """System parameters that can be customised through a JSON file.

    Attributes:
        initial_funds: Starting system funds.
        recruitment_cost: Funds deducted for each newly recruited rider.
        default_rider_speed: Movement speed in units per tick.
        delivery_fee: Funds credited for each completed delivery.
        operating_cost_per_busy_tick: Funds deducted per busy rider per tick.
        max_riders: Maximum number of riders that may be recruited.
        max_orders_per_rider: Maximum number of queued orders per rider.
        file_path: Path of the configuration file.
        state_file: Path where the system state is saved on exit.
    """

    _INT_FIELDS = (
        "initial_funds",
        "recruitment_cost",
        "default_rider_speed",
        "delivery_fee",
        "operating_cost_per_busy_tick",
        "max_riders",
        "max_orders_per_rider",
    )

    def __init__(
        self,
        initial_funds: int = 1000,
        recruitment_cost: int = 100,
        default_rider_speed: int = DEFAULT_RIDER_SPEED,
        delivery_fee: int = 30,
        operating_cost_per_busy_tick: int = 1,
        max_riders: int = 10,
        max_orders_per_rider: int = 2,
        file_path: str = DEFAULT_CONFIG_PATH,
        state_file: str = DEFAULT_STATE_PATH,
    ) -> None:
        """Create a configuration object with the given parameters."""
        self.initial_funds = int(initial_funds)
        self.recruitment_cost = int(recruitment_cost)
        self.default_rider_speed = int(default_rider_speed)
        self.delivery_fee = int(delivery_fee)
        self.operating_cost_per_busy_tick = int(operating_cost_per_busy_tick)
        self.max_riders = int(max_riders)
        self.max_orders_per_rider = int(max_orders_per_rider)
        self.file_path = file_path
        self.state_file = state_file

    @classmethod
    def load(cls, file_path: Optional[str] = None) -> "Configuration":
        """Load configuration from a JSON file.

        Args:
            file_path: Path of the JSON file. Defaults to DEFAULT_CONFIG_PATH.

        Returns:
            A Configuration instance. Defaults are used for any missing or
            invalid entries, and when the file cannot be read.
        """
        path = file_path or DEFAULT_CONFIG_PATH
        config = cls(file_path=path)
        if not os.path.exists(path):
            logger.info("Configuration file %s not found; using defaults.", path)
            return config
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Could not read configuration %s: %s", path, exc)
            return config
        if not isinstance(data, dict):
            logger.warning("Configuration %s must contain a JSON object.", path)
            return config
        for field in cls._INT_FIELDS:
            if field in data:
                try:
                    setattr(config, field, int(data[field]))
                except (TypeError, ValueError):
                    logger.warning("Invalid value for %s; keeping default.", field)
        if isinstance(data.get("state_file"), str):
            config.state_file = data["state_file"]
        return config

    def to_dict(self) -> Dict[str, Any]:
        """Return the configuration as a dictionary suitable for JSON."""
        data: Dict[str, Any] = {field: getattr(self, field) for field in self._INT_FIELDS}
        data["state_file"] = self.state_file
        return data

    def save(self, file_path: Optional[str] = None) -> str:
        """Write the configuration to a JSON file.

        Args:
            file_path: Destination path. Defaults to ``self.file_path``.

        Returns:
            The path that was written.
        """
        path = file_path or self.file_path
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        return path
