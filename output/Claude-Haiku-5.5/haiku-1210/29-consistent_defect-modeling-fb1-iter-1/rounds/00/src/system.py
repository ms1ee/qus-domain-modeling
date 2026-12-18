"""System manager: funds, rider recruitment, dispatch and simulation ticks."""

import json
import logging
import math
import os
from typing import Any, Dict, List, Optional

import globalvar
from globalvar import get_value, set_value
from order import OrderManager, find_best_rider_for_order
from order_model import STATUS_COMPLETED, STATUS_PENDING, Order
from path_planner import MAP_SIZE, PathPlanner
from rider import IDLE, Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_min_funds": 300,
    "recruit_cost": 500,
}


def load_config(path: Optional[str] = None) -> Dict[str, int]:
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Path to a JSON configuration file. Missing or invalid files
            are ignored with a logged warning.

    Returns:
        A dictionary of configuration values.
    """
    config = dict(DEFAULT_CONFIG)
    if not path or not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        for key in DEFAULT_CONFIG:
            if key in data:
                config[key] = int(data[key])
    except (OSError, ValueError, TypeError) as exc:
        logger.warning("could not read config %s: %s", path, exc)
    return config


class SystemManager:
    """Core coordinator for funds, riders, orders and simulated time.

    Attributes:
        config: Active configuration values.
        order_manager: Order creation and assignment helper.
        path_planner: Route planner used for ETAs and display.
    """

    def __init__(self, config: Optional[Dict[str, int]] = None) -> None:
        """Create the system manager and initialise global state.

        Args:
            config: Optional overrides for DEFAULT_CONFIG.
        """
        self.config: Dict[str, int] = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        set_value("funds", int(self.config["initial_funds"]))
        set_value("riders", [])
        set_value("rider_id_counter", 0)
        set_value("running_state", True)
        set_value("tick", 0)
        self.order_manager = OrderManager()
        self.path_planner = PathPlanner()

    # ----------------------------------------------------------- state
    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The list of riders managed by the system."""
        return get_value("riders", [])

    @property
    def rider_id_counter(self) -> int:
        """Last rider ID issued."""
        return int(get_value("rider_id_counter", 0))

    @property
    def tick(self) -> int:
        """Current simulated time."""
        return int(get_value("tick", 0))

    @property
    def running_state(self) -> bool:
        """Main loop control flag."""
        return bool(get_value("running_state", True))

    def stop(self) -> None:
        """Request that the main loop terminate."""
        set_value("running_state", False)

    # -------------------------------------------------------- riders
    def idle_rider_count(self) -> int:
        """Return the number of riders with no active order."""
        return sum(1 for r in self.riders if r.is_idle())

    def recruit_rider(self) -> Rider:
        """Create a new rider, deducting the recruitment cost from funds.

        Returns:
            The newly recruited Rider.
        """
        new_id = self.rider_id_counter + 1
        set_value("rider_id_counter", new_id)
        rider = Rider(new_id)
        self.riders.append(rider)
        self.funds = self.funds - int(self.config["recruit_cost"])
        logger.info("recruited rider %s; funds now %s", new_id, self.funds)
        return rider

    def maybe_recruit(self) -> int:
        """Recruit riders while funds allow and pending orders exceed idle riders.

        Returns:
            Number of riders recruited.
        """
        added = 0
        min_funds = int(self.config["recruit_min_funds"])
        while self.funds >= min_funds and len(self.order_manager.pending_orders()) > self.idle_rider_count():
            self.recruit_rider()
            added += 1
        return added

    # ------------------------------------------------------- orders
    def assign_pending_order(self, order: Order) -> Optional[Rider]:
        """Assign ``order`` to the best rider, if any rider exists.

        Returns:
            The assigned Rider, or None if no rider is available.
        """
        if not self.riders:
            return None
        rider = find_best_rider_for_order(order)
        self.order_manager.assign(order, rider)
        return rider

    def estimate_route(self, rider: Rider, order: Order) -> Dict[str, Any]:
        """Compute the planned route, its length and the ETA in ticks.

        Args:
            rider: Rider that would serve the order.
            order: The order.

        Returns:
            Dictionary with keys ``route``, ``length`` and ``eta``.
        """
        route = self.path_planner.build_route(
            [(rider.x, rider.y), order.res_pos, order.cus_pos]
        )
        length = PathPlanner.route_length(route)
        eta = math.ceil(length / rider.speed) if rider.speed else 0
        return {"route": route, "length": length, "eta": eta}

    def submit_order(self, res_pos, cus_pos) -> Dict[str, Any]:
        """Create an order, recruit if needed and assign it.

        Args:
            res_pos: Restaurant coordinates.
            cus_pos: Customer coordinates.

        Returns:
            Dictionary with keys ``order``, ``new_rider`` (bool), ``rider``
            (Rider or None), ``route``, ``length`` and ``eta``.
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        added = self.maybe_recruit()
        rider = self.assign_pending_order(order)
        result: Dict[str, Any] = {
            "order": order,
            "new_rider": added > 0,
            "rider": rider,
            "route": [],
            "length": 0,
            "eta": 0,
        }
        if rider is not None:
            result.update(self.estimate_route(rider, order))
        return result

    def dispatch_pending(self) -> int:
        """Try to assign every pending order, recruiting when allowed.

        Returns:
            Number of orders assigned during this call.
        """
        assigned = 0
        for order in list(self.order_manager.pending_orders()):
            self.maybe_recruit()
            if self.assign_pending_order(order) is None:
                break
            assigned += 1
        return assigned

    # ---------------------------------------------------- simulation
    def tick_once(self) -> int:
        """Advance the simulation by one tick.

        Every rider moves, then pending orders are dispatched.

        Returns:
            The new tick value.
        """
        set_value("tick", self.tick + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # keep the simulation running on errors
                logger.exception("rider %s failed to move", rider.rider_id)
        self.dispatch_pending()
        return self.tick

    def run_ticks(self, count: int) -> int:
        """Advance the simulation by ``count`` ticks.

        Args:
            count: Number of ticks to run.

        Returns:
            The final tick value.
        """
        for _ in range(count):
            self.tick_once()
        return self.tick

    # ----------------------------------------------------- checks
    def consistency_check(self) -> List[str]:
        """Check internal state consistency.

        Returns:
            List of human-readable problem descriptions (empty if healthy).
        """
        issues: List[str] = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if not (0 <= rider.x <= MAP_SIZE and 0 <= rider.y <= MAP_SIZE):
                issues.append(f"rider {rider.rider_id} is outside the map")
            if not self.path_planner.is_street(rider.x, rider.y):
                issues.append(f"rider {rider.rider_id} is off the street grid")
            current = rider.current_order()
            if rider.state != IDLE and current is None:
                issues.append(f"rider {rider.rider_id} is busy without an order")
            if rider.state == IDLE and current is not None and current.status != "assigned":
                issues.append(f"rider {rider.rider_id} is idle with a started order")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order {order.id} is listed by rider {rider.rider_id} "
                        f"but belongs to {order.rider_id}"
                    )
        for order in self.order_manager.pending_orders():
            if order.rider_id is not None:
                issues.append(f"pending order {order.id} has a rider")
        if not isinstance(get_value("funds"), int):
            issues.append("funds is not an integer")
        return issues

    # ------------------------------------------------- persistence
    def to_dict(self) -> Dict[str, Any]:
        """Return the full system state as a JSON-serialisable dictionary."""
        return {
            "config": self.config,
            "funds": self.funds,
            "tick": self.tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.orders],
        }

    def save_state(self, path: str) -> None:
        """Write the system state to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global variables and create the system manager.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    config = load_config(config_path)
    return SystemManager(config)
