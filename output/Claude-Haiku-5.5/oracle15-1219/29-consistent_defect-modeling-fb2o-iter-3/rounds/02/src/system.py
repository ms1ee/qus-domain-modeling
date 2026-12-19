"""System-level state management, recruitment and simulation control."""

import json
import logging
import math
import os
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order import OrderManager, find_best_rider_for_order
from order_model import Order
from path_planner import GridMap, PathPlanner
from rider import IDLE, PICKING_UP, Rider

logger = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
    "rider_speed": 20,
    "spawn_x": 400,
    "spawn_y": 400,
}


def load_config(path: str = CONFIG_PATH) -> Dict[str, Any]:
    """Load system parameters from a JSON file.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Dictionary of configuration overrides (empty if the file is missing or invalid).
    """
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration root must be an object")
        return data
    except (OSError, ValueError) as exc:
        logger.warning("Could not load configuration %s: %s", path, exc)
        return {}


class SystemManager:
    """Core manager for funds, riders, orders and simulated time.

    Attributes:
        config: Effective system parameters (defaults merged with overrides).
        grid_map: Street grid description.
        planner: Path planner used for route estimation.
        order_manager: Owner of all orders.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Create the system manager.

        Args:
            config: Optional parameter overrides.
        """
        self.config: Dict[str, Any] = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        self.grid_map = GridMap()
        self.planner = PathPlanner(self.grid_map)
        self.order_manager = OrderManager()

    # ----------------------------------------------------------- global state
    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        """Set system funds."""
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """Dynamic list of all riders."""
        return globalvar.get_value("riders", [])

    @property
    def tick_count(self) -> int:
        """Current simulated time in ticks."""
        return int(globalvar.get_value("tick", 0))

    @property
    def is_running(self) -> bool:
        """Main loop control flag."""
        return bool(globalvar.get_value("is_running", True))

    @is_running.setter
    def is_running(self, value: bool) -> None:
        """Set the main loop control flag."""
        globalvar.set_value("is_running", bool(value))

    # ---------------------------------------------------------------- riders
    def idle_rider_count(self) -> int:
        """Number of riders that are currently free."""
        return sum(1 for rider in self.riders if rider.is_idle())

    def pending_order_count(self) -> int:
        """Number of orders not yet assigned to a rider."""
        return len(self.order_manager.pending_orders())

    def create_rider(self) -> Rider:
        """Recruit a new rider, deducting the recruitment cost from funds.

        Returns:
            The newly created Rider at the spawn point.
        """
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        self.funds = self.funds - int(self.config["recruit_cost"])
        rider = Rider(
            counter,
            x=int(self.config["spawn_x"]),
            y=int(self.config["spawn_y"]),
            speed=int(self.config["rider_speed"]),
        )
        self.riders.append(rider)
        logger.info("Recruited rider #%s (funds now %s)", counter, self.funds)
        return rider

    def should_recruit(self, pending_count: int) -> bool:
        """Return True when a new rider should be recruited.

        Conditions: funds >= recruit_threshold and pending orders exceed idle riders.
        """
        return (self.funds >= int(self.config["recruit_threshold"])
                and pending_count > self.idle_rider_count())

    def maybe_recruit(self, pending_count: int) -> bool:
        """Recruit a rider if the recruitment conditions are met.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            True if a rider was created.
        """
        if self.should_recruit(pending_count):
            self.create_rider()
            return True
        return False

    # ---------------------------------------------------------------- orders
    def assign_order(self, order: Order) -> Optional[Rider]:
        """Assign an order to the best rider.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        self.order_manager.assign(order, rider)
        return rider

    def _estimate_route(self, rider: Rider, order: Order) -> Tuple[List[Tuple[int, int]], int]:
        """Build the rider's route (current position -> restaurant -> customer) and ETA."""
        route = self.planner.build_route(
            (rider.x, rider.y), [order.restaurant, order.customer]
        )
        steps = max(0, len(route) - 1)
        eta = math.ceil(steps / rider.speed) if rider.speed > 0 else 0
        return route, eta

    def submit_order(self, restaurant: Tuple[int, int], customer: Tuple[int, int]) -> Dict[str, Any]:
        """Create an order, recruit if needed, and assign it.

        Args:
            restaurant: Raw restaurant coordinates (0-1000).
            customer: Raw customer coordinates (0-1000).

        Returns:
            Dictionary with keys: order, new_rider (bool), rider (Rider or None),
            route (list of points) and eta (ticks).
        """
        order = self.order_manager.create_order(restaurant, customer)
        new_rider = self.maybe_recruit(self.pending_order_count())
        rider = self.assign_order(order)
        route: List[Tuple[int, int]] = []
        eta = 0
        if rider is not None:
            route, eta = self._estimate_route(rider, order)
        return {
            "order": order,
            "new_rider": new_rider,
            "rider": rider,
            "route": route,
            "eta": eta,
        }

    def dispatch_pending(self) -> int:
        """Try to assign every pending order, recruiting riders when required.

        Returns:
            Number of orders assigned during this call.
        """
        assigned = 0
        for order in self.order_manager.pending_orders():
            self.maybe_recruit(self.pending_order_count())
            if self.assign_order(order) is None:
                break
            assigned += 1
        return assigned

    # ------------------------------------------------------------- simulation
    def tick(self) -> int:
        """Advance the simulation by one tick.

        Every rider moves one step, then pending orders are dispatched.

        Returns:
            The new tick count.
        """
        globalvar.set_value("tick", self.tick_count + 1)
        for rider in list(self.riders):
            rider.move()
        self.dispatch_pending()
        return self.tick_count

    def run_ticks(self, count: int) -> int:
        """Run several ticks in a row.

        Args:
            count: Number of ticks to simulate.

        Returns:
            The final tick count.
        """
        for _ in range(max(0, int(count))):
            self.tick()
        return self.tick_count

    def check_consistency(self) -> List[str]:
        """Verify and repair rider/order state consistency.

        Returns:
            Human-readable list of issues found and repaired.
        """
        issues: List[str] = []
        for rider in self.riders:
            active = rider.active_orders()
            if rider.state != IDLE and not active:
                issues.append(
                    f"Rider #{rider.rider_id} was {rider.state_name} with no active orders; reset to Idle"
                )
                rider.state = IDLE
                rider.special_case = False
            elif rider.state == IDLE and active:
                issues.append(f"Rider #{rider.rider_id} was Idle with queued orders; resumed pickup")
                rider.state = PICKING_UP
                active[0].set_status("picking_up")
            if not self.grid_map.is_street(rider.x, rider.y):
                issues.append(f"Rider #{rider.rider_id} is off the street grid at ({rider.x}, {rider.y})")
        return issues

    def status_snapshot(self) -> Dict[str, Any]:
        """Return a snapshot of the system state for display."""
        return {
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_count": len(self.riders),
            "pending_orders": self.pending_order_count(),
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "state": r.state_name,
                    "active_orders": [o.id for o in r.active_orders()],
                    "total_orders": len(r.orders),
                }
                for r in self.riders
            ],
        }

    def save_state(self, path: str) -> None:
        """Persist configuration, riders and order history as JSON.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "config": self.config,
            "funds": self.funds,
            "tick": self.tick_count,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)


def init_system(config_path: str = CONFIG_PATH) -> SystemManager:
    """Initialise global variables and create the system manager.

    Args:
        config_path: Optional path to the JSON configuration file.

    Returns:
        A ready-to-use SystemManager.
    """
    globalvar._init()
    config = load_config(config_path)
    system = SystemManager(config)
    globalvar.set_value("funds", int(system.config["initial_funds"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("is_running", True)
    globalvar.set_value("tick", 0)
    return system
