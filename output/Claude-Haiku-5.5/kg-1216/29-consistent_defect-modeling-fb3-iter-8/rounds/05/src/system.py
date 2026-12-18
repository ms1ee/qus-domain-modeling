"""Core system manager: funds, riders, order dispatch and simulated time."""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from config import DEFAULT_CONFIG_PATH, MAP_SIZE, load_config, save_json
from order import OrderManager
from order_model import STATUS_PICKING_UP, Order
from path_planner import Grid, PathPlanner, Route
from rider import RIDER_IDLE, RIDER_PICKING_UP, Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Manages funds, the rider fleet, order dispatch and the simulation clock.

    All shared state lives in :mod:`globalvar`; this class offers typed access
    to it and the high-level operations used by the command interface.
    """

    def __init__(self) -> None:
        """Create the manager; :func:`init_system` must have been called first."""
        self.order_manager = OrderManager(PathPlanner(get_grid()))

    # ------------------------------------------------------------------ state
    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last rider ID handed out."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("is_running", False))

    @is_running.setter
    def is_running(self, value: bool) -> None:
        globalvar.set_value("is_running", bool(value))

    @property
    def simulated_time(self) -> int:
        """Current simulated tick."""
        return int(globalvar.get_value("simulated_time", 0))

    @simulated_time.setter
    def simulated_time(self, value: int) -> None:
        globalvar.set_value("simulated_time", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The mutable rider list."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def params(self) -> Dict[str, int]:
        """Loaded business parameters."""
        return globalvar.get_value("params", {}) or {}

    # ---------------------------------------------------------------- riders
    def idle_riders(self) -> List[Rider]:
        """Return riders that currently have no active orders."""
        return [rider for rider in self.riders if not rider.active_orders()]

    def get_rider(self, rider_id: Optional[int]) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or ``None``."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def can_recruit(self) -> bool:
        """Return True if funds meet the recruitment threshold."""
        return self.funds >= int(self.params.get("recruit_min_funds", 300))

    def recruit_rider(self) -> Rider:
        """Create a new rider, deduct the recruitment cost and register it."""
        cost = int(self.params.get("recruit_cost", 500))
        self.funds = self.funds - cost
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Recruited rider #%d (cost %d, funds now %d)",
                    rider.rider_id, cost, self.funds)
        return rider

    # ---------------------------------------------------------------- orders
    def active_orders(self) -> List[Order]:
        """Return all pending and in-progress orders sorted by ID."""
        return sorted(self.order_manager.active_orders(), key=lambda o: o.id)

    def submit_order(self, restaurant: Tuple[int, int],
                     customer: Tuple[int, int]) -> Dict[str, Any]:
        """Create an order, recruit if needed and assign it to a rider.

        Recruitment rule: when the number of pending orders exceeds the number
        of idle riders and funds are sufficient, a new rider is recruited.

        Args:
            restaurant: Raw ``(x, y)`` restaurant coordinates.
            customer: Raw ``(x, y)`` customer coordinates.

        Returns:
            Dictionary with keys ``order``, ``rider`` (may be None),
            ``new_rider`` (bool), ``route`` (Route or None) and ``funds``.
        """
        order = Order(restaurant, customer)
        self.order_manager.add_pending(order)
        new_rider_added = False

        for pending in list(self.order_manager.pending):
            idle_count = len(self.idle_riders())
            if len(self.order_manager.pending) > idle_count and self.can_recruit():
                self.recruit_rider()
                new_rider_added = True
            if self.order_manager.assign(pending) is None:
                break

        rider = self.get_rider(order.rider_id)
        route: Optional[Route] = None
        if rider is not None:
            route = self.order_manager.build_route(rider, order)
        return {
            "order": order,
            "rider": rider,
            "new_rider": new_rider_added,
            "route": route,
            "funds": self.funds,
        }

    # ------------------------------------------------------------ simulation
    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Rider priority rotates each tick to prevent starvation in path
        conflicts. Errors raised by an individual rider are logged and the
        simulation continues (error recovery).
        """
        self.simulated_time = self.simulated_time + 1
        globalvar.set_value("occupied_positions", set())
        globalvar.set_value("tick_active", True)
        try:
            riders = list(self.riders)
            if riders:
                offset = self.simulated_time % len(riders)
                riders = riders[offset:] + riders[:offset]
            for rider in riders:
                try:
                    rider.move()
                except Exception:  # defensive recovery
                    logger.exception("Rider #%d failed to move; state reset to idle",
                                     rider.rider_id)
                    rider.state = RIDER_IDLE
        finally:
            globalvar.set_value("tick_active", False)
        self.check_consistency(fix=True)

    def run_ticks(self, count: int) -> int:
        """Advance the simulation by ``count`` ticks.

        Returns:
            Number of orders completed during these ticks.
        """
        before = len(self.order_manager.completed_orders())
        for _ in range(count):
            self.tick()
        return len(self.order_manager.completed_orders()) - before

    def check_consistency(self, fix: bool = True) -> List[str]:
        """Verify rider and order state consistency.

        Args:
            fix: When True, inconsistent states are corrected in place.

        Returns:
            List of human-readable issue descriptions found.
        """
        issues: List[str] = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)

            if rider.state not in (RIDER_IDLE, RIDER_PICKING_UP, 2):
                issues.append(f"rider #{rider.rider_id} has invalid state {rider.state}")
                if fix:
                    rider.state = RIDER_IDLE

            active = rider.active_orders()
            if not active and rider.state != RIDER_IDLE:
                issues.append(f"rider #{rider.rider_id} is busy without orders")
                if fix:
                    rider.state = RIDER_IDLE
                    rider.special_case = False
            if active and rider.state == RIDER_IDLE:
                issues.append(f"rider #{rider.rider_id} has orders but is idle")
                if fix:
                    rider.state = RIDER_PICKING_UP
                    active[0].status = STATUS_PICKING_UP

            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(f"order #{order.id} is linked to a different rider")

            if not (0 <= rider.x <= MAP_SIZE and 0 <= rider.y <= MAP_SIZE):
                issues.append(f"rider #{rider.rider_id} is outside the map")
                if fix:
                    rider.x = min(max(rider.x, 0), MAP_SIZE)
                    rider.y = min(max(rider.y, 0), MAP_SIZE)

        for issue in issues:
            logger.warning("Consistency issue: %s", issue)
        return issues

    # ----------------------------------------------------------- persistence
    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the system state."""
        return {
            "funds": self.funds,
            "simulated_time": self.simulated_time,
            "rider_id_counter": self.rider_id_counter,
            "parameters": dict(self.params),
            "riders": [
                {
                    "rider_id": rider.rider_id,
                    "x": rider.x,
                    "y": rider.y,
                    "speed": rider.speed,
                    "state": rider.state,
                    "special_case": rider.special_case,
                    "order_ids": [order.id for order in rider.orders],
                    "log": rider.log,
                }
                for rider in self.riders
            ],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }

    def save_state(self, path: str) -> bool:
        """Persist the system snapshot as JSON to ``path``."""
        return save_json(path, self.snapshot())


def get_grid() -> Grid:
    """Return the shared grid stored by :func:`init_system`, creating it if needed."""
    grid = globalvar.get_value("grid")
    if grid is None:
        grid = Grid()
        globalvar.set_value("grid", grid)
    return grid


def init_system(config_path: str = DEFAULT_CONFIG_PATH) -> SystemManager:
    """Initialise all global parameters and return the system manager.

    Sets system funds (default 1000), an empty rider list, rider ID counter 0,
    running state True, simulated time 0, the 8x8 grid and the loaded
    business parameters.

    Args:
        config_path: Optional JSON configuration file path.

    Returns:
        The initialised :class:`SystemManager`.
    """
    globalvar._init()
    params = load_config(config_path)
    globalvar.set_value("params", params)
    globalvar.set_value("funds", params["initial_funds"])
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("is_running", True)
    globalvar.set_value("simulated_time", 0)
    globalvar.set_value("occupied_positions", set())
    globalvar.set_value("tick_active", False)
    globalvar.set_value("grid", Grid())
    manager = SystemManager()
    globalvar.set_value("system", manager)
    logger.info("System initialised with funds=%d", manager.funds)
    return manager
