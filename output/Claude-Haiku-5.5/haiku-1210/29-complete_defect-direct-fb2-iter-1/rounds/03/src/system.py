"""System initialisation, funds management, recruitment and time stepping."""

import json
import logging
import os
from typing import Any, Dict, List

import globalvar
from rider import IDLE, Rider

logger = logging.getLogger(__name__)

CONFIG_FILE = "dispatch_config.json"
STATE_FILE = "dispatch_state.json"

DEFAULT_CONFIG: Dict[str, int] = {
    "map_size": 800,
    "cell_size": 100,
    "initial_funds": 300,
    "recruit_threshold": 300,
    "hiring_cost": 300,
    "delivery_fee": 120,
    "rider_speed": 50,
    "rider_tick_cost": 1,
}


def load_config(path: str = CONFIG_FILE) -> Dict[str, int]:
    """Load system parameters from a JSON file, falling back to defaults.

    Unknown keys and non-integer values are ignored with a warning.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Dictionary of system parameters.
    """
    config = dict(DEFAULT_CONFIG)
    if not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read config %s: %s; using defaults", path, exc)
        return config
    if not isinstance(data, dict):
        logger.error("Config %s must contain a JSON object", path)
        return config
    for key, value in data.items():
        if key in DEFAULT_CONFIG and isinstance(value, int) and not isinstance(value, bool):
            config[key] = value
        else:
            logger.warning("Ignoring invalid config entry %r", key)
    return config


def init_system() -> None:
    """Initialise all global state and load the configuration.

    Riders start as an empty list, the rider id counter is 0, the system is
    running, and the tick counter is 0.
    """
    globalvar._init()
    config = load_config()
    globalvar.set_value("config", config)
    globalvar.set_value("funds", config["initial_funds"])
    globalvar.set_value("riders", [])
    globalvar.set_value("orders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("order_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    logger.info("System initialised with config %s", config)


def _config() -> Dict[str, int]:
    """Return the active configuration dictionary."""
    config = globalvar.get_value("config")
    return config if config else DEFAULT_CONFIG


class SystemManager:
    """Manages funds, the rider fleet and the simulation clock."""

    def get_funds(self) -> int:
        """Return the current system funds."""
        return globalvar.get_value("funds", 0)

    def adjust_funds(self, delta: int) -> None:
        """Add ``delta`` (may be negative) to the system funds.

        Args:
            delta: Amount to add.
        """
        globalvar.set_value("funds", self.get_funds() + int(delta))

    def riders(self) -> List[Rider]:
        """Return the list of riders."""
        return globalvar.get_value("riders")

    def find_rider(self, rider_id: int):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders():
            if rider.rider_id == rider_id:
                return rider
        return None

    def spawn_rider(self) -> Rider:
        """Create a new idle rider and add it to the fleet.

        Returns:
            The newly created Rider.
        """
        rider_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id)
        rider.speed = int(_config()["rider_speed"])
        self.riders().append(rider)
        logger.info("Recruited rider %s", rider_id)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider from the fleet.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed, False otherwise.
        """
        rider = self.find_rider(rider_id)
        if rider is None or rider.state != IDLE or rider.orders:
            return False
        self.riders().remove(rider)
        logger.info("Removed rider %s", rider_id)
        return True

    def check_recruitment(self) -> int:
        """Recruit riders while funds are at or above the threshold.

        Each hire costs ``hiring_cost``.

        Returns:
            Number of riders recruited.
        """
        config = _config()
        count = 0
        while self.get_funds() >= config["recruit_threshold"]:
            self.adjust_funds(-config["hiring_cost"])
            self.spawn_rider()
            count += 1
        return count

    def tick(self) -> None:
        """Advance the simulation by one tick.

        Moves every rider, charges operating costs and checks recruitment.
        A rider whose update raises an exception is reset to idle so that
        the system keeps running.
        """
        globalvar.set_value("tick", globalvar.get_value("tick", 0) + 1)
        for rider in list(self.riders()):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recovery path
                logger.exception("Rider %s failed; resetting", rider.rider_id)
                self._recover_rider(rider)
        self.adjust_funds(-_config()["rider_tick_cost"] * len(self.riders()))
        self.check_recruitment()

    def _recover_rider(self, rider: Rider) -> None:
        """Reset a rider to a consistent idle-or-queued state.

        Args:
            rider: Rider to recover.
        """
        rider.state = IDLE
        rider.path = []
        rider.special_case = False
        rider.log_event("recovered", None)

    def check_consistency(self) -> List[str]:
        """Check the fleet and order state for inconsistencies.

        Returns:
            List of human-readable problem descriptions (empty when healthy).
        """
        issues = []
        map_size = int(_config()["map_size"])
        for rider in self.riders():
            if rider.state not in (0, 1, 2):
                issues.append(f"Rider {rider.rider_id} has invalid state {rider.state}")
            if rider.state == IDLE and rider.path:
                issues.append(f"Idle rider {rider.rider_id} has a planned path")
            if rider.state != IDLE and not rider.orders:
                issues.append(f"Rider {rider.rider_id} is busy without orders")
            if not (0 <= rider.x <= map_size and 0 <= rider.y <= map_size):
                issues.append(f"Rider {rider.rider_id} is outside the map")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"Order {order.id} on rider {rider.rider_id} "
                        f"is recorded for rider {order.rider_id}"
                    )
        return issues

    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "config": dict(_config()),
            "funds": self.get_funds(),
            "tick": globalvar.get_value("tick", 0),
            "riders": [rider.to_dict() for rider in self.riders()],
            "orders": [order.to_dict() for order in globalvar.get_value("orders")],
        }


def save_state(path: str = STATE_FILE) -> None:
    """Persist the system parameters, riders and order history as JSON.

    Args:
        path: Destination file path.

    Raises:
        OSError: If the file cannot be written.
    """
    data = SystemManager().snapshot()
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    logger.info("State saved to %s", path)
