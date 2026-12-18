"""System-level resource management: funds, rider pool, order flow and persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional, Sequence

import globalvar
from order import OrderManager
from order_model import ACTIVE_STATUSES, ORDER_PENDING, Order
from path_planner import PathPlanner
from rider import Rider

logger = logging.getLogger(__name__)

CHECK_INTERVAL = 10


class SystemManager:
    """Core coordinator for funds, riders, orders and the simulation clock.

    Funds, riders, time and the running flag live in ``globalvar``.
    """

    def __init__(self) -> None:
        """Create the manager with a fresh order manager."""
        self.order_manager = OrderManager()
        self._planner = PathPlanner()

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def params(self) -> Dict[str, Any]:
        """Return the system parameter dictionary."""
        return globalvar.get_value("params")

    @property
    def funds(self) -> int:
        """Return the current fund balance."""
        return int(globalvar.get_value("funds", 0))

    def _set_funds(self, value: int) -> None:
        """Store a new fund balance."""
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """Return the rider list."""
        return globalvar.get_value("riders")

    @property
    def time(self) -> int:
        """Return the current simulated tick."""
        return int(globalvar.get_value("time", 0))

    @property
    def running(self) -> bool:
        """Return True while the main loop should continue."""
        return bool(globalvar.get_value("running", False))

    def stop(self) -> None:
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)

    def idle_riders(self) -> List[Rider]:
        """Return riders with no active orders."""
        return [r for r in self.riders if not r.active_orders()]

    # ------------------------------------------------------------------
    # Recruitment
    # ------------------------------------------------------------------
    def recruit_rider(self) -> Rider:
        """Create a new rider and deduct the recruitment cost.

        Returns:
            The newly created Rider.
        """
        cost = int(self.params["recruit_cost"])
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        self._set_funds(self.funds - cost)
        logger.info("Recruited rider %d (cost %d, funds now %d)",
                    counter, cost, self.funds)
        return rider

    def should_recruit(self) -> bool:
        """Return True when funds allow recruitment and demand exceeds idle riders."""
        threshold = int(self.params["recruit_threshold"])
        pending = len(self.order_manager.pending_orders())
        return self.funds >= threshold and pending > len(self.idle_riders())

    def try_recruit(self) -> List[Rider]:
        """Recruit riders while the recruitment condition holds.

        Returns:
            List of riders created during this call.
        """
        recruited: List[Rider] = []
        while self.should_recruit():
            recruited.append(self.recruit_rider())
        return recruited

    # ------------------------------------------------------------------
    # Order flow
    # ------------------------------------------------------------------
    def submit_order(self, coords: Sequence[Any]) -> Dict[str, Any]:
        """Create an order, recruit if needed, and assign it.

        Args:
            coords: Four raw coordinates [rx, ry, cx, cy].

        Returns:
            Dictionary with keys order, rider (None if still pending), and
            new_riders (list of riders recruited for this request).
        """
        order = self.order_manager.create_order(coords)
        new_riders = self.try_recruit()
        assignments = self.order_manager.assign_pending()
        return {
            "order": order,
            "rider": assignments.get(order.id),
            "new_riders": new_riders,
        }

    # ------------------------------------------------------------------
    # Simulation clock
    # ------------------------------------------------------------------
    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Each step is:
        1. Increment the clock.
        2. Recruit riders and assign pending orders.
        3. Move every rider. A failing rider is recovered and the others still run.
        4. Run a consistency check every CHECK_INTERVAL ticks.
        """
        globalvar.set_value("time", self.time + 1)
        try:
            self.try_recruit()
            self.order_manager.assign_pending()
        except Exception:  # noqa: BLE001 - keep the simulation alive
            logger.exception("Dispatch step failed")
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001
                logger.exception("Rider %s movement failed; recovering",
                                 rider.rider_id)
                rider.recover()
        if self.time % CHECK_INTERVAL == 0:
            for issue in self.check_consistency():
                logger.warning(issue)

    def check_consistency(self) -> List[str]:
        """Detect and repair inconsistent order/rider links.

        Active orders that are not attached to a valid rider are reset to
        pending so they can be reassigned. Every rider's derived state is
        also recomputed.

        Returns:
            Human-readable descriptions of the problems that were repaired.
        """
        issues: List[str] = []
        rider_map = {r.rider_id: r for r in self.riders}
        for order in self.order_manager.all_orders():
            if order.status not in ACTIVE_STATUSES:
                continue
            rider = rider_map.get(order.rider_id)
            if rider is None or order not in rider.orders:
                issues.append(
                    f"Order #{order.id} was active without a valid rider; "
                    "reset to pending.")
                order.status = ORDER_PENDING
                order.rider_id = None
                order.accepted_time = None
                for other in self.riders:
                    if order in other.orders:
                        other.orders.remove(order)
        for rider in self.riders:
            rider.recover()
        positions = [r.position for r in self.riders]
        for point in self._planner.find_collisions(positions):
            logger.debug("Riders share location %s (allowed)", point)
        return issues

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def save_state(self, path: str) -> None:
        """Write parameters, funds, riders and orders to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "params": dict(self.params),
            "funds": self.funds,
            "time": self.time,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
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
            "orders": [o.to_dict() for o in self.order_manager.all_orders()],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)

    def load_params(self, path: str) -> bool:
        """Load system parameters from a JSON configuration file.

        The file may hold a top-level "params" object or the parameter keys
        directly. Unknown keys are ignored.

        Args:
            path: Path to the configuration file.

        Returns:
            True if the file was read and applied, False otherwise.
        """
        if not os.path.exists(path):
            logger.info("No configuration file at %s; using defaults", path)
            return False
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            logger.error("Could not read configuration %s: %s", path, exc)
            return False
        source = data.get("params", data) if isinstance(data, dict) else {}
        for key in globalvar.DEFAULT_PARAMS:
            if key in source:
                try:
                    self.params[key] = int(source[key])
                except (TypeError, ValueError):
                    logger.error("Invalid value for parameter %s", key)
        return True


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialize global state and return a ready SystemManager.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        A SystemManager with funds set to the initial value.
    """
    globalvar._init()
    manager = SystemManager()
    if config_path:
        manager.load_params(config_path)
    globalvar.set_value("funds", int(manager.params["initial_funds"]))
    return manager
