"""System manager: funds, rider recruitment, order dispatch and simulation clock."""

import json
import logging
import os
from typing import Any, Dict, Optional, Tuple

from globalvar import _init, get_value, set_value
from order import OrderManager
from path_planner import PathPlanner
from rider import Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruitment_cost": 300,
    "max_riders": 10,
}

_PLANNER = PathPlanner()


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load system parameters from a JSON file, falling back to defaults.

    Unknown keys are ignored; non-integer values fall back to the default.

    Args:
        path: Path to a JSON configuration file. May be None or missing.

    Returns:
        A dictionary with the effective configuration.
    """
    config = dict(DEFAULT_CONFIG)
    if not path or not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s: %s", path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("Config %s is not a JSON object; using defaults.", path)
        return config
    for key in DEFAULT_CONFIG:
        value = data.get(key)
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            config[key] = value
    return config


class SystemManager:
    """Core coordinator for funds, riders, orders and the simulated clock.

    Attributes:
        funds: Current system funds (may become negative).
        rider_recruitment_cost: Cost deducted for each recruited rider.
        max_riders: Upper bound on the number of riders.
        rider_id_counter: Last issued rider identifier.
        is_running: Controls the main loop.
        current_tick: Simulated time in ticks.
        order_manager: The OrderManager used for order creation/assignment.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Initialise the system state and the shared global store.

        Args:
            config: Optional overrides for DEFAULT_CONFIG keys.
        """
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.funds = int(cfg["initial_funds"])
        self.rider_recruitment_cost = int(cfg["recruitment_cost"])
        self.max_riders = int(cfg["max_riders"])
        self.rider_id_counter = 0
        self.is_running = True
        self.current_tick = 0
        self.config = cfg
        set_value("riders", [])
        set_value("orders", [])
        set_value("current_tick", 0)
        set_value("is_running", True)
        set_value("rider_id_counter", 0)
        set_value("funds", self.funds)
        self.order_manager = OrderManager()

    @property
    def riders(self):
        """Return the live list of riders from the global store."""
        return get_value("riders")

    def _sync_globals(self) -> None:
        """Mirror mutable system state into the global store."""
        set_value("funds", self.funds)
        set_value("current_tick", self.current_tick)
        set_value("rider_id_counter", self.rider_id_counter)
        set_value("is_running", self.is_running)

    def can_recruit(self) -> bool:
        """Return True if funds cover a recruit and the rider cap is not reached."""
        return (
            self.funds >= self.rider_recruitment_cost
            and len(self.riders) < self.max_riders
        )

    def needs_more_riders(self) -> bool:
        """Return True when there is no idle rider (all riders are busy)."""
        if not self.riders:
            return True
        return not any(not rider.orders for rider in self.riders)

    def recruit_rider(self) -> Optional[Rider]:
        """Recruit a new rider if funds and capacity allow.

        Returns:
            The new Rider, or None if recruitment was not possible.
        """
        if not self.can_recruit():
            logger.info("Recruitment skipped (funds=%d)", self.funds)
            return None
        self.funds -= self.rider_recruitment_cost
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        self._sync_globals()
        logger.info("Recruited rider %d; funds now %d", rider.rider_id, self.funds)
        return rider

    def _dispatch(self, order) -> Tuple[Optional[Rider], bool]:
        """Recruit if needed and assign ``order``.

        Returns:
            Tuple of (assigned rider or None, whether a rider was recruited).
        """
        recruited = False
        if self.needs_more_riders() and self.can_recruit():
            recruited = self.recruit_rider() is not None
        rider = self.order_manager.assign_order(order)
        return rider, recruited

    def submit_order(self, restaurant_pos: Any, customer_pos: Any) -> Dict[str, Any]:
        """Create an order, recruit if necessary and assign it to a rider.

        Args:
            restaurant_pos: ``[x, y]`` of the restaurant (0-800).
            customer_pos: ``[x, y]`` of the customer (0-800).

        Returns:
            A dictionary with keys: success, order, rider, new_rider,
            rider_position, route, route_length, message.

        Raises:
            RuntimeError: If the system is not running.
            ValueError: If coordinates are invalid.
        """
        if not self.is_running:
            raise RuntimeError("System is not running.")
        order = self.order_manager.create_order(restaurant_pos, customer_pos)
        rider, new_rider = self._dispatch(order)
        self._sync_globals()
        if rider is None:
            return {
                "success": False,
                "order": order,
                "rider": None,
                "new_rider": False,
                "rider_position": None,
                "route": [],
                "route_length": 0,
                "message": "No rider available and funds are insufficient to recruit.",
            }
        start = rider.position
        pickup = _PLANNER.plan(start, order.restaurant)
        delivery = _PLANNER.plan(order.restaurant, order.customer)
        route = pickup + delivery
        route_length = _PLANNER.route_length(start, route)
        return {
            "success": True,
            "order": order,
            "rider": rider,
            "new_rider": new_rider,
            "rider_position": start,
            "route": route,
            "route_length": route_length,
            "message": "Order accepted.",
        }

    def _retry_pending_orders(self) -> None:
        """Try to assign orders that are still pending."""
        for order in list(get_value("orders", [])):
            if order.status == "pending":
                self._dispatch(order)

    def tick(self) -> int:
        """Advance the simulation by one tick.

        Retries pending orders, then moves every rider one step.

        Returns:
            The new value of ``current_tick``.
        """
        if not self.is_running:
            return self.current_tick
        self.current_tick += 1
        self._sync_globals()
        self._retry_pending_orders()
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - recovery path
                logger.exception("Rider %d failed to move; resetting state.", rider.rider_id)
                rider.state = 0
        return self.current_tick

    def shutdown(self) -> None:
        """Stop the main loop."""
        self.is_running = False
        self._sync_globals()

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "config": dict(self.config),
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in get_value("orders", [])],
        }

    def save_state(self, path: str) -> None:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("System state saved to %s", path)


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global variables and create the system manager.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialised SystemManager.
    """
    _init()
    config = load_config(config_path)
    manager = SystemManager(config)
    set_value("system", manager)
    logger.info("System initialised with funds=%d", manager.funds)
    return manager
