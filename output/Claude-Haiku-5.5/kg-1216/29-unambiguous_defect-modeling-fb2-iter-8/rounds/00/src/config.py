"""System configuration loaded from and saved to a JSON file."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass, fields
from typing import Any, Dict

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = "config.json"


@dataclass
class Config:
    """Tunable parameters of the dispatch simulator.

    Attributes:
        initial_funds: Starting system funds (may be negative later on).
        recruitment_cost: Funds deducted for every recruited rider.
        rider_speed: Movement speed of new riders in units per tick.
        tick_duration: Seconds to pause after each tick (0 = no pause).
        min_riders: Number of riders recruited at startup.
        max_riders: Upper bound on the number of riders.
        max_rider_load: Maximum number of active orders per rider.
        delivery_fee: Funds earned for every delivered order.
        file_path: Path of the configuration file.
        state_path: Path of the JSON file where state is saved on exit.
        log_path: Path of the log file.
    """

    initial_funds: int = 10000
    recruitment_cost: int = 1000
    rider_speed: int = 50
    tick_duration: int = 0
    min_riders: int = 2
    max_riders: int = 20
    max_rider_load: int = 3
    delivery_fee: int = 300
    file_path: str = DEFAULT_CONFIG_PATH
    state_path: str = "state.json"
    log_path: str = "dispatch.log"

    def to_dict(self) -> Dict[str, Any]:
        """Return the configuration as a plain dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Config":
        """Build a configuration from a dictionary, ignoring unknown keys.

        Args:
            data: Mapping of configuration names to values.

        Returns:
            A new Config instance.
        """
        known = {f.name for f in fields(cls)}
        values = {key: value for key, value in data.items() if key in known}
        return cls(**values)

    def validate(self) -> None:
        """Correct obviously invalid parameters and log every correction."""
        if self.rider_speed <= 0:
            logger.warning("rider_speed must be positive; using 50.")
            self.rider_speed = 50
        if self.recruitment_cost < 0:
            logger.warning("recruitment_cost must not be negative; using 0.")
            self.recruitment_cost = 0
        if self.min_riders < 0:
            self.min_riders = 0
        if self.max_riders < self.min_riders:
            logger.warning("max_riders below min_riders; raising max_riders.")
            self.max_riders = self.min_riders
        if self.max_rider_load < 1:
            self.max_rider_load = 1
        if self.tick_duration < 0:
            self.tick_duration = 0

    @classmethod
    def load(cls, path: str = DEFAULT_CONFIG_PATH) -> "Config":
        """Load configuration from ``path``.

        If the file does not exist, a default file is created. If the file
        is corrupt, defaults are used and the error is logged.

        Args:
            path: Location of the JSON configuration file.

        Returns:
            The loaded (or default) Config instance.
        """
        if not os.path.exists(path):
            config = cls(file_path=path)
            try:
                config.save(path)
            except OSError as exc:
                logger.warning("Could not create config file %s: %s", path, exc)
            return config
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if not isinstance(data, dict):
                raise ValueError("configuration root must be an object")
            config = cls.from_dict(data)
        except (OSError, ValueError, TypeError) as exc:
            logger.error("Invalid configuration %s (%s); using defaults.", path, exc)
            config = cls(file_path=path)
        config.file_path = path
        config.validate()
        return config

    def save(self, path: str | None = None) -> None:
        """Write the configuration to a JSON file.

        Args:
            path: Destination path; defaults to ``file_path``.
        """
        target = path or self.file_path
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
