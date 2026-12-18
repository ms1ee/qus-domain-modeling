"""System-level management: funds, riders, orders and the simulation tick."""

from __future__ import annotations

import json
import logging
import math
import os
from typing import Any

import globalvar
from grid_map import LATTICE_STEP, grid_cell_of
from order import OrderManager, find_best_rider_for_order
from order_model import (STATUS_ASSIGNED, STATUS_DELIVERING,
                         STATUS_PICKING_UP, Order)
from path_planner import PathPlanner
from rider import Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: dict[str, int] = {
    "initial_funds": 1000,
    "recruitment_cost": 100,
    "min_riders": 2,
    "max_riders": 12,
    "rider_speed": 100,
}

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
DEFAULT_STATE_PATH = os.path.join(BASE_DIR, "dispatch_state.json")


def load_config(path: str = CONFIG_PATH) -> dict[str, int]:
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Location of the JSON configuration file.

    Returns:
        A dictionary with every key of DEFAULT_CONFIG.
    """
    config = dict(DEFAULT_CONFIG)
    if not os.path.exists(path):
        return config
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s: %s", path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("Config %s must contain a JSON object.", path)
        return config
    for key in DEFAULT_CONFIG:
        if key in data:
            try:
                config[key] = int(data[key])
            except (TypeError, ValueError):
                logger.warning("Invalid value for config key %r.", key)
    config["rider_speed"] = max(1, config["rider_speed"])
    return config


class SystemManager:
    """Core manager for funds, riders, orders and the simulated clock.

    Attributes:
        funds: System funds (integer, may become negative).
        rider_id_counter: Last issued rider identifier.
        is_running: Controls the main loop.
        recruitment_cost: Cost deducted for each recruited rider.
        simulated_time: Current tick count.
        order_manager: Owner of all orders.
        config: Effective configuration values.
    """

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        """Create the system state.

        Args:
            config: Optional overrides of DEFAULT_CONFIG.
        """
        merged = dict(DEFAULT_CONFIG)
        merged.update(config or {})
        self.config: dict[str, Any] = merged
        self.funds: int = int(merged["initial_funds"])
        self.rider_id_counter: int = 0
        self.is_running: bool = True
        self.recruitment_cost: int = int(merged["recruitment_cost"])
        self.simulated_time: int = 0
        self.order_manager = OrderManager()
        self._planner = PathPlanner()
        globalvar.set_value("riders", [])
        globalvar.set_value("simulated_time", 0)

    @property
    def riders(self) -> list[Rider]:
        """The shared rider list stored in the global store."""
        return globalvar.get_value("riders")

    def recruit_rider(self) -> Rider | None:
        """Recruit a new rider if funds and capacity allow.

        Returns:
            The new Rider, or None when funds are insufficient or the
            maximum rider count is reached.
        """
        if len(self.riders) >= int(self.config["max_riders"]):
            return None
        if self.funds < self.recruitment_cost:
            return None
        self.funds -= self.recruitment_cost
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        rider.speed = int(self.config["rider_speed"])
        self.riders.append(rider)
        logger.info("Recruited rider %s.", rider.rider_id)
        return rider

    def ensure_minimum_riders(self) -> None:
        """Recruit riders until the configured minimum is reached."""
        while len(self.riders) < int(self.config["min_riders"]):
            if self.recruit_rider() is None:
                break

    def submit_order(self, restaurant: Any, customer: Any) -> dict[str, Any]:
        """Create an order, assign a rider and build the route summary.

        Args:
            restaurant: Restaurant ``(x, y)`` in 0-800.
            customer: Customer ``(x, y)`` in 0-800.

        Returns:
            A dictionary describing the order, the assigned rider, whether a
            rider was newly recruited, and the route (starting at the rider's
            current position) with speed and ETA.
        """
        order = self.order_manager.create_order(restaurant, customer,
                                                self.simulated_time)
        rider, new_rider = self._find_or_recruit(order)
        result: dict[str, Any] = {
            "order": order,
            "order_id": order.id,
            "restaurant": order.restaurant,
            "customer": order.customer,
            "restaurant_cell": grid_cell_of(*order.restaurant),
            "customer_cell": grid_cell_of(*order.customer),
            "rider_id": None,
            "new_rider": new_rider,
            "assigned": False,
            "speed": None,
            "route": [],
            "eta_ticks": None,
            "status": order.status,
        }
        if rider is None:
            order.mark_waiting()
            result["status"] = order.status
            return result
        self.order_manager.assign(order, rider)
        segment = self._planner.plan_route(
            rider.position, [order.restaurant, order.customer]) or []
        route = [rider.position] + segment
        steps = len(segment)
        eta = math.ceil(steps * LATTICE_STEP / max(1, rider.speed))
        result.update(rider_id=rider.rider_id, assigned=True,
                      speed=rider.speed, route=route, eta_ticks=eta,
                      status=order.status)
        return result

    def assign_pending_orders(self) -> None:
        """Try to assign every unassigned order (recruiting if needed)."""
        for order in self.order_manager.unassigned_orders():
            rider, _ = self._find_or_recruit(order)
            if rider is not None:
                self.order_manager.assign(order, rider)
            else:
                order.mark_waiting()

    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Each rider moves one tick, consistency is checked, pending orders are
        dispatched and the minimum rider count is maintained.
        """
        self.simulated_time += 1
        globalvar.set_value("simulated_time", self.simulated_time)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # keep the simulation running
                logger.exception("Rider %s failed during tick.",
                                 rider.rider_id)
                rider.repair()
        self.check_consistency()
        self.assign_pending_orders()
        self.ensure_minimum_riders()

    def check_consistency(self) -> list[str]:
        """Detect and repair inconsistent rider/order states.

        Returns:
            Human-readable descriptions of the repairs performed.
        """
        issues: list[str] = []
        riders_by_id = {r.rider_id: r for r in self.riders}
        for rider in self.riders:
            if rider.repair():
                issues.append(f"rider {rider.rider_id} state reset")
        for order in self.order_manager.active_orders():
            if order.status not in (STATUS_ASSIGNED, STATUS_PICKING_UP,
                                    STATUS_DELIVERING):
                continue
            owner = riders_by_id.get(order.rider_id)
            if owner is None or order not in owner.orders:
                order.mark_waiting()
                issues.append(f"order {order.id} returned to waiting queue")
        for issue in issues:
            logger.warning("Consistency repair: %s", issue)
        return issues

    def shutdown(self) -> None:
        """Stop the main loop."""
        self.is_running = False

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable snapshot of the system state."""
        return {
            "config": self.config,
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "simulated_time": self.simulated_time,
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "order_ids": [o.id for o in r.orders],
                    "log": r.log,
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in self.order_manager.orders],
        }

    def save_state(self, path: str = DEFAULT_STATE_PATH) -> str:
        """Persist the system state as JSON (atomic write).

        Args:
            path: Destination file.

        Returns:
            The path written.
        """
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, indent=2)
        os.replace(tmp_path, path)
        return path

    def _find_or_recruit(self, order: Order) -> tuple[Rider | None, bool]:
        """Find the best rider, recruiting a new one if none is available.

        Returns:
            Tuple of (rider or None, True if a rider was newly recruited).
        """
        rider = find_best_rider_for_order(order)
        if rider is not None:
            return rider, False
        if self.recruit_rider() is None:
            return None, False
        return find_best_rider_for_order(order), True


def init_system() -> SystemManager:
    """Initialise global state, load configuration and create the system.

    Returns:
        A ready-to-use SystemManager with the minimum number of riders.
    """
    globalvar._init()
    config = load_config()
    system = SystemManager(config)
    system.ensure_minimum_riders()
    logger.info("System initialised with %d rider(s).", len(system.riders))
    return system
