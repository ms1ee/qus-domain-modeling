"""System initialization, fund management, recruitment and persistence."""

import json
import logging
from typing import Any, Dict, Optional

from globalvar import _init, get_value, set_value
from order import OrderManager
from rider import Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Core manager for funds, riders and the running state.

    Attributes:
        funds: Current system funds (integer, may be negative).
        rider_list: The dynamic list of riders (shared global list).
        rider_id_counter: Counter used to produce unique rider IDs.
        running_state: Boolean controlling the main loop.
        current_tick: Simulated time, incremented by tick().
        order_manager: The OrderManager for this system.
    """

    def __init__(self) -> None:
        config = get_value("config")
        self.funds = int(config["initial_funds"])
        self.rider_list = get_value("riders")
        self.rider_id_counter = 0
        self.running_state = True
        self.current_tick = 0
        self.order_manager = OrderManager()
        set_value("current_tick", self.current_tick)
        set_value("system", self)

    @property
    def config(self) -> Dict[str, Any]:
        """Return the active configuration dictionary."""
        return get_value("config")

    def add_funds(self, amount: int) -> None:
        """Add (or subtract, if negative) an integer amount of funds."""
        self.funds += int(amount)

    def on_delivery(self, order: Any) -> None:
        """Credit the delivery fee when an order is completed."""
        self.add_funds(self.config["delivery_fee"])
        logger.info("Order %s delivered; funds now %s", order.id, self.funds)

    def should_recruit(self) -> bool:
        """Return True when funds reach the recruitment threshold."""
        return self.funds >= self.config["recruit_threshold"]

    def recruit_rider(self) -> Rider:
        """Create a new rider with an auto-incremented ID.

        The recruitment cost is deducted from funds.

        Returns:
            The newly created Rider (status idle).
        """
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.rider_list.append(rider)
        self.funds -= int(self.config["recruit_cost"])
        logger.info("Recruited rider %s", rider.rider_id)
        return rider

    def check_recruitment(self) -> Optional[Rider]:
        """Recruit a rider if the funds condition is met.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        if self.should_recruit():
            return self.recruit_rider()
        return None

    def find_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with the given ID, or None."""
        for rider in self.rider_list:
            if rider.rider_id == rider_id:
                return rider
        return None

    def tick(self) -> None:
        """Advance the simulation by one tick and move every rider."""
        self.current_tick += 1
        set_value("current_tick", self.current_tick)
        for rider in list(self.rider_list):
            try:
                rider.move()
            except Exception:  # error recovery: isolate faulty riders
                logger.exception("Rider %s failed during tick", rider.rider_id)
                self.recover_rider(rider)

    def recover_rider(self, rider: Rider) -> None:
        """Reset a rider to a consistent idle state after an exception."""
        rider.state = 0
        rider.special_case = False
        rider.wait_ticks = 0

    def shutdown(self) -> None:
        """Stop the main loop."""
        self.running_state = False

    def to_dict(self) -> Dict[str, Any]:
        """Serialize system state to a JSON-compatible dictionary."""
        return {
            "config": dict(self.config),
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "current_tick": self.current_tick,
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "order_ids": [o.id for o in r.orders],
                }
                for r in self.rider_list
            ],
            "orders": [o.to_dict() for o in self.order_manager.orders],
        }

    def save_state(self, path: str) -> None:
        """Write the system state to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, indent=2)
        logger.info("State saved to %s", path)


def load_config(path: str) -> Dict[str, Any]:
    """Load system parameters from a JSON configuration file.

    The file may contain a ``"config"`` object whose integer values override
    the defaults. Missing or invalid files are reported and defaults are kept.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        The active configuration dictionary.
    """
    config = get_value("config")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        logger.warning("Config file %s not found; using defaults", path)
        return config
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read config %s: %s", path, exc)
        return config

    overrides = data.get("config", {}) if isinstance(data, dict) else {}
    for key, value in overrides.items():
        if key not in config:
            logger.warning("Unknown config key ignored: %s", key)
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            logger.warning("Config key %s must be an integer; ignored", key)
            continue
        config[key] = value
    return config


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialize global state and create the SystemManager.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialized SystemManager.
    """
    _init()
    if config_path:
        load_config(config_path)
    manager = SystemManager()
    logger.info("System initialized with funds %s", manager.funds)
    return manager
