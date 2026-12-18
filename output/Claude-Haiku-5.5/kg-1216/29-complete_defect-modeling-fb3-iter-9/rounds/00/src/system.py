"""System management: funds, rider recruitment, simulated time and persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from globalvar import get_value, set_value
from grid_map import GridMap
from order import OrderManager
from order_model import Order
from path_planner import PathPlanner
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")


def load_config(path: str) -> Dict[str, Any]:
    """Load system parameters from a JSON file and merge them into the config.

    If the file contains ``initial_funds`` the fund balance is reset to it.

    Args:
        path: Path to a JSON object file.

    Returns:
        The resulting configuration dictionary.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is malformed or not an object.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    config = dict(get_value("config") or {})
    config.update(data)
    set_value("config", config)
    if "initial_funds" in data:
        set_value("funds", int(data["initial_funds"]))
    return config


def init_system() -> "SystemManager":
    """Initialise global state and return the SystemManager.

    Resets every global variable to its startup value (empty rider list,
    rider id counter 0, running state True, tick 0) and loads config.json
    when it exists. Invalid configuration files are logged and ignored.

    Returns:
        A ready-to-use SystemManager.
    """
    globalvar._init()
    if os.path.exists(CONFIG_PATH):
        try:
            load_config(CONFIG_PATH)
        except (OSError, ValueError) as exc:
            logger.warning("ignoring configuration file: %s", exc)
    return SystemManager()


class SystemManager:
    """Core coordinator for funds, riders, orders and simulated time."""

    def __init__(self) -> None:
        """Create the grid, planner and order manager."""
        self.grid = GridMap()
        self.planner = PathPlanner(self.grid)
        self.order_manager = OrderManager()

    # ------------------------------------------------------------------
    # Global state accessors
    # ------------------------------------------------------------------
    @property
    def config(self) -> Dict[str, Any]:
        """Return the configuration dictionary."""
        return get_value("config")

    @property
    def funds(self) -> int:
        """Return the current fund balance (may be negative)."""
        return int(get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Return the last issued rider id."""
        return int(get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        set_value("rider_id_counter", int(value))

    @property
    def is_running(self) -> bool:
        """Return the main loop control flag."""
        return bool(get_value("is_running", True))

    @is_running.setter
    def is_running(self, value: bool) -> None:
        set_value("is_running", bool(value))

    @property
    def current_tick(self) -> int:
        """Return the simulated time in ticks."""
        return int(get_value("current_tick", 0))

    @property
    def riders(self) -> List[Rider]:
        """Return the rider list."""
        return get_value("riders")

    @property
    def orders(self) -> List[Order]:
        """Return the list of all orders."""
        return get_value("orders")

    # ------------------------------------------------------------------
    # Riders
    # ------------------------------------------------------------------
    def next_rider_id(self) -> int:
        """Increment and return the unique rider id."""
        self.rider_id_counter = self.rider_id_counter + 1
        return self.rider_id_counter

    def create_rider(self) -> Rider:
        """Create a new idle rider and add it to the rider list."""
        rider = Rider(self.next_rider_id())
        self.riders.append(rider)
        logger.info("rider %s recruited", rider.rider_id)
        return rider

    def recruit_if_funded(self) -> List[Rider]:
        """Recruit riders while funds are at or above the threshold.

        Each recruitment costs ``recruit_cost`` from the funds.

        Returns:
            The list of newly created riders (possibly empty).
        """
        threshold = int(self.config.get("recruit_threshold", 300))
        cost = max(1, int(self.config.get("recruit_cost", 300)))
        new_riders: List[Rider] = []
        while self.funds >= threshold:
            self.funds = self.funds - cost
            new_riders.append(self.create_rider())
        return new_riders

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------
    def submit_order(self, res_pos, cus_pos) -> Dict[str, Any]:
        """Create an order, recruit if funded and assign it to a rider.

        Args:
            res_pos: ``(x, y)`` restaurant location (0-800).
            cus_pos: ``(x, y)`` customer location (0-800).

        Returns:
            A dict with keys "order", "rider", "new_rider" (bool),
            "restaurant" and "customer" (grid cell centers).

        Raises:
            ValueError / TypeError: On invalid coordinates.
            RuntimeError: If no rider could be assigned.
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        new_riders = self.recruit_if_funded()
        rider = self.order_manager.assign(order)
        if rider is None:
            self.order_manager.cancel(order)
            raise RuntimeError(
                f"no rider available (funds={self.funds}, "
                f"recruit threshold={self.config.get('recruit_threshold')})"
            )
        return {
            "order": order,
            "rider": rider,
            "new_rider": bool(new_riders),
            "restaurant": order.res_pos,
            "customer": order.cus_pos,
        }

    def run_until_completed(self, order: Order) -> int:
        """Advance the simulation until ``order`` is completed.

        Returns:
            The number of ticks elapsed.

        Raises:
            RuntimeError: If the order is not completed within
                ``max_ticks_per_order`` ticks.
        """
        limit = int(self.config.get("max_ticks_per_order", 10000))
        start = self.current_tick
        while order.status != "completed":
            if self.current_tick - start >= limit:
                raise RuntimeError(f"order {order.id} did not complete in {limit} ticks")
            self.tick()
        return self.current_tick - start

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def tick(self) -> int:
        """Advance simulated time by one tick.

        Every rider moves, completed orders are settled, and recruitment is
        re-evaluated. Exceptions raised by a rider are logged and the rider
        is reset so the rest of the system keeps running.

        Returns:
            The new current tick.
        """
        set_value("current_tick", self.current_tick + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # error recovery: keep the system running
                logger.exception("rider %s failed; resetting its state", rider.rider_id)
                rider.reset_route()
        self.order_manager.settle_completed()
        self.recruit_if_funded()
        return self.current_tick

    def status_snapshot(self) -> Dict[str, Any]:
        """Return a dictionary describing the current system state."""
        active = [o for o in self.orders if o.status not in ("completed", "cancelled")]
        return {
            "tick": self.current_tick,
            "funds": self.funds,
            "rider_count": len(self.riders),
            "active_orders": len(active),
            "riders": [r.to_dict() for r in self.riders],
        }

    def shutdown(self) -> None:
        """Stop the main loop."""
        self.is_running = False

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def save_state(self, path: Optional[str] = None) -> str:
        """Write system parameters, riders and order history to JSON.

        Args:
            path: Destination file; defaults to the configured history file.

        Returns:
            The path written.
        """
        target = path or self.config.get("history_file", "dispatch_state.json")
        data = {
            "config": self.config,
            "funds": self.funds,
            "current_tick": self.current_tick,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.orders],
        }
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("state saved to %s", target)
        return target
