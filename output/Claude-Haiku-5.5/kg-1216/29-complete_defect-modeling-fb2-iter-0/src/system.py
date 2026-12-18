"""System initialization and the core SystemManager.

SystemManager owns system funds, the rider roster, the order manager, the
path planner and the display manager. It also drives the simulation tick.
"""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from display import DisplayManager
from order import OrderManager
from path_planner import PathPlanner, validate_point
from rider import Rider

logger = logging.getLogger(__name__)

DEFAULT_STATE_FILE = "dispatch_state.json"


def load_config(path: Optional[str]) -> Dict[str, int]:
    """Load system parameters from a JSON file, falling back to defaults.

    Only known keys are accepted. Invalid values are ignored with a warning.

    Args:
        path: Path to a JSON configuration file, or None for defaults.

    Returns:
        The effective configuration dictionary.
    """
    config: Dict[str, int] = dict(globalvar.DEFAULT_CONFIG)
    if path is None:
        return config
    if not os.path.exists(path):
        logger.warning("Config file %s not found; using defaults", path)
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read config %s: %s; using defaults", path, exc)
        return config
    if not isinstance(data, dict):
        logger.error("Config %s must contain a JSON object; using defaults", path)
        return config
    for key, value in data.items():
        if key not in config:
            logger.warning("Ignoring unknown config key %r", key)
            continue
        try:
            config[key] = int(value)
        except (TypeError, ValueError):
            logger.warning("Invalid value for config key %r; ignored", key)
    return config


def init_system(config_path: Optional[str] = None) -> "SystemManager":
    """Initialize global state and create the system manager.

    Sets up the rider list, rider ID counter (0), running state (True),
    simulated time (0), and automatically recruits the first rider if funds
    allow.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialized SystemManager.
    """
    globalvar._init()
    config = load_config(config_path)
    globalvar.set_value("config", config)
    globalvar.set_value("funds", int(config["initial_funds"]))
    globalvar.set_value("current_tick", 0)
    manager = SystemManager(config)
    manager.bootstrap()
    return manager


class SystemManager:
    """Core coordinator for funds, riders, orders and simulated time."""

    def __init__(self, config: Dict[str, int]) -> None:
        """Create the manager with the given configuration.

        Args:
            config: Effective system parameters.
        """
        self.config = dict(config)
        self.rider_id_counter = 0
        self.is_running = True
        self.path_planner = PathPlanner()
        self.order_manager = OrderManager()
        self.display = DisplayManager()

    # ------------------------------------------------------------------ #
    # Global-backed state
    # ------------------------------------------------------------------ #
    @property
    def funds(self) -> int:
        """System funds (integer, may be negative)."""
        return int(globalvar.get_value("funds", 0) or 0)

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def current_tick(self) -> int:
        """Current simulated tick."""
        return int(globalvar.get_value("current_tick", 0) or 0)

    @property
    def riders(self) -> List[Rider]:
        """The live rider list (stored in the global store)."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    # ------------------------------------------------------------------ #
    # Rider management
    # ------------------------------------------------------------------ #
    def bootstrap(self) -> None:
        """Run startup recruitment checks."""
        self.check_recruitment()
        logger.info("System initialized with %d rider(s)", len(self.riders))

    def create_rider(self) -> Rider:
        """Create a new idle rider with an auto-incremented ID."""
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Rider %d recruited", rider.rider_id)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider that has no assigned orders.

        Returns:
            True if the rider was removed, False otherwise.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if rider.orders or rider.state != 0:
                    logger.warning("Rider %d is busy and cannot be removed", rider_id)
                    return False
                self.riders.remove(rider)
                return True
        return False

    def check_recruitment(self) -> bool:
        """Recruit a rider when funds reach the threshold.

        The hiring cost is deducted from funds. Recruitment stops at
        ``max_riders``.

        Returns:
            True if a rider was added.
        """
        threshold = int(self.config["recruit_threshold"])
        if self.funds < threshold:
            return False
        if len(self.riders) >= int(self.config["max_riders"]):
            logger.warning("Maximum rider count reached; no recruitment")
            return False
        self.create_rider()
        self.funds = self.funds - int(self.config["rider_hire_cost"])
        return True

    # ------------------------------------------------------------------ #
    # Orders and simulation
    # ------------------------------------------------------------------ #
    def start_order(self, restaurant_pos, customer_pos) -> Dict[str, Any]:
        """Create an order, recruit if needed, assign it and plan its route.

        Args:
            restaurant_pos: Restaurant ``(x, y)`` coordinates (0-800).
            customer_pos: Customer ``(x, y)`` coordinates (0-800).

        Returns:
            A dictionary with keys: order_id, restaurant, customer,
            new_rider, rider_id, speed, estimated_ticks, route, points,
            pending.
        """
        res = validate_point(restaurant_pos)
        cus = validate_point(customer_pos)
        new_rider = self.check_recruitment()
        order = self.order_manager.create_order(res, cus)
        rider = self.order_manager.assign_order(order)
        result: Dict[str, Any] = {
            "order_id": order.id,
            "restaurant": order.res_center,
            "customer": order.cus_center,
            "new_rider": new_rider,
            "rider_id": None,
            "speed": None,
            "estimated_ticks": None,
            "route": None,
            "points": [],
            "pending": rider is None,
        }
        if rider is None:
            self.order_manager.pending.append(order)
            logger.warning("No rider available; order %d is pending", order.id)
            return result

        route = self.path_planner.plan_multi(
            [rider.position, order.res_center, order.cus_center], speed=rider.speed
        )
        result.update(
            {
                "rider_id": rider.rider_id,
                "speed": rider.speed,
                "estimated_ticks": route.estimated_ticks,
                "route": route,
                "points": [rider.position] + list(route.waypoints),
            }
        )
        return result

    def tick(self) -> None:
        """Advance the simulation by one tick.

        Every rider moves once. Pending orders are retried, and recruitment is
        checked. Errors in one rider are logged and do not stop the others.
        """
        if not self.is_running:
            return
        globalvar.set_value("current_tick", self.current_tick + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # error recovery: reset the rider and continue
                logger.exception("Rider %d failed during tick; recovering", rider.rider_id)
                rider._path = []
        self.order_manager.try_assign_pending()
        self.check_recruitment()

    def check_consistency(self) -> List[str]:
        """Return a list of detected state inconsistencies (empty if OK)."""
        issues: List[str] = []
        ids = [r.rider_id for r in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider IDs detected")
        for rider in self.riders:
            if rider.state == 0 and rider.orders:
                issues.append(f"rider #{rider.rider_id} is idle but has orders")
            if rider.state != 0 and not rider.orders:
                issues.append(f"rider #{rider.rider_id} is busy without orders")
        for order in self.order_manager.active_orders():
            if order.assigned_rider_id is None and order not in self.order_manager.pending:
                issues.append(f"order #{order.id} is neither assigned nor pending")
        return issues

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    def save_state(self, path: str = DEFAULT_STATE_FILE) -> str:
        """Write configuration, riders and order history to a JSON file.

        Returns:
            The path that was written.
        """
        data = {
            "config": self.config,
            "system": {
                "funds": self.funds,
                "current_tick": self.current_tick,
                "rider_id_counter": self.rider_id_counter,
            },
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)
        return path
