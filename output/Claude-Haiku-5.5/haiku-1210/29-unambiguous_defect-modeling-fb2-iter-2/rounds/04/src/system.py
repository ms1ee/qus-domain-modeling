"""System-level state management and initialisation.

``SystemManager`` owns the funds, rider recruitment, the simulation clock and
persistence. ``init_system`` resets the global store and builds the manager.
"""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from order_model import Order
from rider import DEFAULT_SPEED, Rider

logger = logging.getLogger("dispatch.system")

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 1000,
    "recruitment_cost": 200,
    "max_riders": 10,
    "delivery_fee": 80,
    "rider_speed": DEFAULT_SPEED,
}


def load_config(path: Optional[str] = None) -> Dict[str, int]:
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Path to a JSON object of parameter overrides, or None.

    Returns:
        Dictionary of configuration values.
    """
    config: Dict[str, int] = dict(DEFAULT_CONFIG)
    if not path:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.info("Config file %s not found; using defaults.", path)
        return config
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read config %s: %s", path, exc)
        return config
    if isinstance(data, dict):
        for key in DEFAULT_CONFIG:
            if key in data:
                try:
                    config[key] = int(data[key])
                except (TypeError, ValueError):
                    logger.error("Invalid value for config key %s", key)
    return config


class SystemManager:
    """Core manager for funds, riders and the simulation clock.

    Attributes:
        funds: Current system balance (may be negative).
        rider_id_counter: Last issued rider identifier.
        is_running: Controls the main loop.
        current_tick: Simulated time in ticks.
        recruitment_cost: Funds deducted per recruited rider.
        max_riders: Maximum number of riders that may be recruited.
        delivery_fee: Income credited for each delivered order.
        rider_speed: Speed given to newly recruited riders.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Create the manager using ``config`` overrides on top of defaults.

        Args:
            config: Optional parameter overrides.
        """
        cfg: Dict[str, Any] = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config: Dict[str, Any] = cfg
        self.funds: int = int(cfg["initial_funds"])
        self.rider_id_counter: int = 0
        self.is_running: bool = True
        self.current_tick: int = 0
        self.recruitment_cost: int = int(cfg["recruitment_cost"])
        self.max_riders: int = int(cfg["max_riders"])
        self.delivery_fee: int = int(cfg["delivery_fee"])
        self.rider_speed: int = int(cfg["rider_speed"])

    @property
    def riders(self) -> List[Rider]:
        """The live rider list stored in the global variable store."""
        return globalvar.get_value("riders", [])

    def can_recruit(self) -> bool:
        """Return True when a new rider can be recruited.

        Requires the system to be running, capacity to remain, and enough
        funds to cover the recruitment cost.
        """
        return (self.is_running
                and len(self.riders) < self.max_riders
                and self.funds >= self.recruitment_cost)

    def recruit_rider(self) -> Rider:
        """Create a new rider, deduct the recruitment cost and register it.

        Returns:
            The newly created Rider.

        Raises:
            RuntimeError: If recruitment is not currently possible.
        """
        if not self.can_recruit():
            raise RuntimeError("Cannot recruit: insufficient funds or capacity.")
        self.funds -= self.recruitment_cost
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter, speed=self.rider_speed)
        self.riders.append(rider)
        logger.info("Recruited rider %d (funds now %d)", rider.rider_id, self.funds)
        return rider

    def tick(self) -> List[Order]:
        """Advance the simulation by one tick.

        Every rider moves once. Delivered orders are recorded in the global
        ``completed_orders`` list and pay the delivery fee.

        Returns:
            Orders completed during this tick.
        """
        self.current_tick += 1
        globalvar.set_value("tick", self.current_tick)
        completed: List[Order] = []
        for rider in list(self.riders):
            try:
                completed.extend(rider.move())
            except Exception:  # Error recovery: keep the other riders moving.
                logger.exception("Rider %d failed to move; resetting it.",
                                 rider.rider_id)
                rider.orders = [o for o in rider.orders if o.status == "completed"]
                rider._set_idle()
        for order in completed:
            self.funds += self.delivery_fee
            history = globalvar.get_value("completed_orders")
            if history is None:
                history = []
                globalvar.set_value("completed_orders", history)
            history.append(order)
            logger.info("Order %d delivered at tick %d", order.id, self.current_tick)
        return completed

    def stop(self) -> None:
        """Request that the main loop terminate."""
        self.is_running = False

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of system, riders and orders."""
        return {
            "config": self.config,
            "funds": self.funds,
            "tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in (globalvar.get_value("orders") or [])],
        }

    def save_state(self, path: str) -> None:
        """Write the current state to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("State saved to %s", path)


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise the global store and create the system manager.

    Args:
        config_path: Optional JSON configuration file path.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    globalvar.set_value("riders", [])
    globalvar.set_value("orders", [])
    globalvar.set_value("completed_orders", [])
    globalvar.set_value("tick", 0)
    manager = SystemManager(load_config(config_path))
    globalvar.set_value("system", manager)
    logger.info("System initialised with funds %d", manager.funds)
    return manager
