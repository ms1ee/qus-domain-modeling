"""System orchestration: funds, rider recruitment, ticks and persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional, Sequence

import globalvar
from globalvar import get_config, get_value, set_value
from order import OrderManager
from order_model import Order
from path_planner import PathPlanner
from rider import DELIVERING, IDLE, PICKING_UP, Rider

logger = logging.getLogger("dispatch.system")

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_FILE = os.path.join(PROJECT_ROOT, "config.json")
STATE_FILE = os.path.join(PROJECT_ROOT, "dispatch_state.json")
VALID_STATES = (IDLE, PICKING_UP, DELIVERING)


class SystemManager:
    """Core coordinator for funds, riders, orders and the simulated clock.

    All mutable state lives in the globalvar store; the properties below are
    thin accessors over it.
    """

    def __init__(self) -> None:
        """Set up the grid, planner, order manager and initial funds.

        On startup the system automatically recruits riders while funds meet
        the hiring threshold, as required by the PRD.
        """
        grid_size = int(get_config("grid_size", 8))
        cell_size = int(get_config("cell_size", 100))
        self.path_planner = PathPlanner(grid_size, cell_size)
        self.grid = self.path_planner.grid
        self.order_manager = OrderManager()
        self.funds = int(get_config("initial_funds", 300))
        self.recruit_if_funded()

    # ------------------------------------------------------------------
    # Global state accessors
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last rider identifier issued."""
        return int(get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        set_value("rider_id_counter", int(value))

    @property
    def current_tick(self) -> int:
        """Number of simulated ticks elapsed."""
        return int(get_value("current_tick", 0))

    @current_tick.setter
    def current_tick(self, value: int) -> None:
        set_value("current_tick", int(value))

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(get_value("is_running", True))

    @is_running.setter
    def is_running(self, value: bool) -> None:
        set_value("is_running", bool(value))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic list of riders."""
        riders = get_value("riders")
        if riders is None:
            riders = []
            set_value("riders", riders)
        return riders

    # ------------------------------------------------------------------
    # Rider CRUD and recruitment
    # ------------------------------------------------------------------
    def create_rider(self) -> Rider:
        """Create a new idle rider with the next unique identifier."""
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Rider %s recruited", rider.rider_id)
        return rider

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with the given id, or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider that has no orders.

        Returns:
            True if the rider was removed, False otherwise.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.state != IDLE or rider.orders:
            return False
        self.riders.remove(rider)
        logger.info("Rider %s removed", rider_id)
        return True

    def recruit_if_funded(self) -> List[Rider]:
        """Hire riders while funds are at or above the hire threshold.

        Each hire costs ``hire_cost`` from the fund balance.

        Returns:
            The list of riders created by this call.
        """
        threshold = int(get_config("hire_threshold", 300))
        hire_cost = int(get_config("hire_cost", 300))
        hired = []
        while self.funds >= threshold:
            self.funds = self.funds - hire_cost
            hired.append(self.create_rider())
        return hired

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------
    def submit_order(self, restaurant_pos: Sequence[int],
                     customer_pos: Sequence[int]) -> Dict[str, Any]:
        """Create an order, recruiting riders first if funds allow.

        Args:
            restaurant_pos: ``(x, y)`` restaurant coordinate.
            customer_pos: ``(x, y)`` customer coordinate.

        Returns:
            Dictionary with keys ``order`` (Order), ``rider`` (Rider or None),
            ``new_rider`` (bool) and ``new_riders`` (list of Rider).
        """
        hired = self.recruit_if_funded()
        order = self.order_manager.create_order(restaurant_pos, customer_pos)
        rider = self.order_manager.try_assign(order)
        return {
            "order": order,
            "rider": rider,
            "new_rider": bool(hired),
            "new_riders": hired,
        }

    def _settle_payments(self) -> List[Order]:
        """Credit the fee for each newly completed order."""
        fee = int(get_config("order_fee", 100))
        completed = self.order_manager.collect_completed()
        for _ in completed:
            self.funds = self.funds + fee
        return completed

    # ------------------------------------------------------------------
    # Simulation clock
    # ------------------------------------------------------------------
    def tick(self) -> List[Order]:
        """Advance the simulation by one tick.

        Order of operations: move every rider, settle completed orders,
        recruit riders if funded, assign pending orders, and repair any
        inconsistent state.

        Returns:
            Orders completed during this tick.
        """
        self.current_tick = self.current_tick + 1
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Rider %s failed to move", rider.rider_id)
        completed = self._settle_payments()
        self.recruit_if_funded()
        self.order_manager.assign_pending()
        issues = self.check_consistency(repair=True)
        for issue in issues:
            logger.warning("Consistency issue repaired: %s", issue)
        return completed

    def shutdown(self) -> None:
        """Stop the main loop."""
        self.is_running = False

    # ------------------------------------------------------------------
    # Consistency and persistence
    # ------------------------------------------------------------------
    def check_consistency(self, repair: bool = True) -> List[str]:
        """Verify internal invariants and optionally repair them.

        Args:
            repair: When True, fix problems in place.

        Returns:
            Human readable descriptions of every issue found.
        """
        issues: List[str] = []
        seen_ids = set()
        limit = self.path_planner.grid.map_size
        for rider in list(self.riders):
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if not (0 <= rider.x <= limit and 0 <= rider.y <= limit):
                issues.append(f"rider {rider.rider_id} outside map")
                if repair:
                    rider.x = min(max(rider.x, 0), limit)
                    rider.y = min(max(rider.y, 0), limit)
            if rider.state not in VALID_STATES:
                issues.append(f"rider {rider.rider_id} has invalid state")
                if repair:
                    rider.state = IDLE
            if rider.state != IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} busy without orders")
                if repair:
                    rider.state = IDLE
                    rider.route = []
            if rider.state == IDLE and rider.route:
                issues.append(f"rider {rider.rider_id} idle with route")
                if repair:
                    rider.route = []
            for order in list(rider.orders):
                if order.status == Order.COMPLETED:
                    issues.append(f"completed order {order.id} still queued")
                    if repair:
                        rider.orders.remove(order)
                elif order.rider_id != rider.rider_id:
                    issues.append(f"order {order.id} rider mismatch")
                    if repair:
                        order.rider_id = rider.rider_id
        return issues

    def save_state(self, path: Optional[str] = None) -> str:
        """Write the simulation snapshot to a JSON file.

        Args:
            path: Destination file; defaults to ``dispatch_state.json`` in the
                project root.

        Returns:
            The path that was written.

        Raises:
            OSError: If the file cannot be written.
        """
        target = path or STATE_FILE
        data = {
            "tick": self.current_tick,
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "config": get_value("config", {}),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.order_history],
        }
        temp_path = target + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(temp_path, target)
        logger.info("State saved to %s", target)
        return target


def load_config_file(path: str = CONFIG_FILE) -> bool:
    """Merge parameters from a JSON configuration file into the config.

    Args:
        path: Path to the JSON file. Missing files are ignored.

    Returns:
        True when the file was loaded, False otherwise.
    """
    if not os.path.exists(path):
        return False
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.warning("Could not read config %s: %s", path, exc)
        return False
    if not isinstance(data, dict):
        logger.warning("Config %s must contain a JSON object", path)
        return False
    config = get_value("config")
    if config is None:
        config = {}
        set_value("config", config)
    config.update(data)
    return True


def init_system() -> SystemManager:
    """Initialise global state and create the system manager.

    Resets the global store, loads optional configuration, and creates the
    SystemManager. The manager recruits the initial rider(s) on construction
    because the initial funds meet the hiring threshold.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    load_config_file(CONFIG_FILE)
    manager = SystemManager()
    set_value("system", manager)
    logger.info("System initialised with %d rider(s)", len(manager.riders))
    return manager
