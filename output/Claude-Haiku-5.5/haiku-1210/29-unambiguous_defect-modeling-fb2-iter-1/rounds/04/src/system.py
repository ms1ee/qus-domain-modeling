"""System management: funds, rider recruitment, simulation loop and persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional, Sequence, Tuple

from globalvar import _init, get_value, set_value
from order import OrderManager
from order_model import Order
from rider import IDLE, Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 2000,
    "rider_cost": 300,
    "max_riders": 10,
}


class SystemManager:
    """Owns system-wide state stored in the global variable store."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Initialise funds, riders, counters and the order manager.

        Args:
            config: Optional overrides for DEFAULT_CONFIG keys.
        """
        self.config: Dict[str, int] = dict(DEFAULT_CONFIG)
        for key, default in DEFAULT_CONFIG.items():
            if config and key in config:
                try:
                    self.config[key] = int(config[key])
                except (TypeError, ValueError):
                    logger.warning("Invalid config value for %s; using %d", key, default)
        self.order_manager = OrderManager()
        set_value("funds", self.config["initial_funds"])
        set_value("rider_id_counter", 0)
        set_value("is_running", True)
        set_value("tick", 0)
        set_value("riders", [])
        set_value("orders", [])

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last issued rider ID."""
        return int(get_value("rider_id_counter", 0))

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(get_value("is_running", False))

    @property
    def tick(self) -> int:
        """Current simulated time."""
        return int(get_value("tick", 0))

    @property
    def riders(self) -> List[Rider]:
        """All riders currently managed by the system."""
        return get_value("riders") or []

    @property
    def orders(self) -> List[Order]:
        """Order history (all orders created in this session)."""
        return get_value("orders") or []

    def shutdown(self) -> None:
        """Stop the main loop."""
        set_value("is_running", False)

    def recruit_rider(self) -> Optional[Rider]:
        """Recruit a new rider if capacity and funds allow.

        Returns:
            The new Rider, or None if the rider limit is reached or funds are
            insufficient.
        """
        if len(self.riders) >= self.config["max_riders"]:
            logger.info("Rider limit %d reached", self.config["max_riders"])
            return None
        cost = self.config["rider_cost"]
        if self.funds < cost:
            logger.info("Insufficient funds (%d) to recruit a rider", self.funds)
            return None
        new_id = self.rider_id_counter + 1
        set_value("rider_id_counter", new_id)
        self.funds = self.funds - cost
        rider = Rider(new_id)
        self.riders.append(rider)
        logger.info("Recruited rider %d (cost %d)", new_id, cost)
        return rider

    def submit_order(self, coords: Sequence[object]) -> Tuple[Order, Rider, bool]:
        """Create an order from coordinates and dispatch it.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            Tuple ``(order, rider, new_rider_added)``.

        Raises:
            ValueError: If the coordinates are invalid.
            RuntimeError: If no rider can take the order.
        """
        order = self.order_manager.create_order(coords)
        try:
            rider, new_rider = self.order_manager.dispatch(order, self)
        except RuntimeError:
            if order in self.orders:
                self.orders.remove(order)
            raise
        return order, rider, new_rider

    def step(self, ticks: int = 1) -> None:
        """Advance the simulation by ``ticks`` units of time.

        Each tick increments the clock and moves every rider. Exceptions in a
        rider's update are logged and the rider is recovered, so one fault
        cannot stop the whole simulation.

        Args:
            ticks: Number of ticks to simulate.
        """
        for _ in range(ticks):
            set_value("tick", self.tick + 1)
            for rider in list(self.riders):
                try:
                    rider.move()
                except Exception:  # noqa: BLE001 - recovery boundary
                    logger.exception("Error moving rider %d; recovering", rider.rider_id)
                    rider.state = IDLE
                    rider.recover()

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable snapshot of the system."""
        return {
            "config": dict(self.config),
            "funds": self.funds,
            "tick": self.tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.orders],
        }

    def save_state(self, path: str) -> None:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        os.replace(tmp_path, path)
        logger.info("State saved to %s", path)


def load_config(path: str) -> Dict[str, Any]:
    """Load system parameters from a JSON file.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Dictionary of parameters, or an empty dict if the file is unusable.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration root must be an object")
        return data
    except (OSError, ValueError) as exc:
        logger.warning("Could not load configuration %s: %s", path, exc)
        return {}


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global state and return the system manager.

    Args:
        config_path: Optional JSON configuration file.

    Returns:
        A configured SystemManager.
    """
    _init()
    config = load_config(config_path) if config_path else {}
    return SystemManager(config)
