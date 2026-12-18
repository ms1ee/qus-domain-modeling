"""System manager: funds, rider recruitment, simulation ticks and persistence."""

import json
import logging
import math

import config
import globalvar
from grid_map import GridMap
from order import OrderManager
from path_planner import PathPlanner
from rider import (
    STATE_DELIVERING,
    STATE_IDLE,
    STATE_PICKING_UP,
    Rider,
)
from order_model import ORDER_DELIVERING

LOGGER = logging.getLogger(__name__)


class SystemManager:
    """Core coordinator for funds, riders, orders and the simulation clock.

    Shared values (funds, riders, tick, running flag) are stored in the
    ``globalvar`` store so that all modules observe the same state.
    """

    def __init__(self):
        self.grid_map = GridMap()
        self.order_manager = OrderManager()
        self.planner = PathPlanner()

    # ------------------------------------------------------------------
    # Shared state accessors
    # ------------------------------------------------------------------
    @property
    def funds(self):
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def rider_id_counter(self):
        """Last rider id handed out."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value):
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def is_running(self):
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("is_running", True))

    @is_running.setter
    def is_running(self, value):
        globalvar.set_value("is_running", bool(value))

    @property
    def current_tick(self):
        """Current simulation tick."""
        return int(globalvar.get_value("current_tick", 0))

    @current_tick.setter
    def current_tick(self, value):
        globalvar.set_value("current_tick", int(value))

    @property
    def riders(self):
        """The list of riders (dynamic array)."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    def get_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_riders(self):
        """Return riders that have no active orders."""
        return [r for r in self.riders if not r.active_orders()]

    # ------------------------------------------------------------------
    # Recruitment
    # ------------------------------------------------------------------
    def create_rider(self):
        """Create a new rider, deduct the recruitment cost and register it.

        Returns:
            Rider: The newly created rider.
        """
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        self.funds = self.funds - config.RECRUIT_COST
        LOGGER.info("Recruited rider %s (funds now %s)", rider.rider_id, self.funds)
        return rider

    def recruit_if_needed(self):
        """Recruit riders while funds allow and pending orders exceed idle riders.

        Returns:
            list[Rider]: Riders created by this call.
        """
        created = []
        while (
            self.funds >= config.RECRUIT_FUND_THRESHOLD
            and self.order_manager.pending_count() > len(self.idle_riders())
        ):
            created.append(self.create_rider())
        return created

    # ------------------------------------------------------------------
    # Order flow
    # ------------------------------------------------------------------
    def submit_order(self, res_pos, cus_pos):
        """Create an order, recruit if needed and dispatch it.

        Args:
            res_pos: ``[restaurant_x, restaurant_y]``.
            cus_pos: ``[customer_x, customer_y]``.

        Returns:
            dict: Keys ``order``, ``rider`` (or None), ``rider_added`` (bool),
            ``new_rider_ids``, ``route`` (waypoints), ``distance`` and
            ``eta_ticks`` (estimated ticks to deliver, or None).

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        new_riders = self.recruit_if_needed()
        self.order_manager.dispatch_pending()

        result = {
            "order": order,
            "rider": None,
            "rider_added": bool(new_riders),
            "new_rider_ids": [r.rider_id for r in new_riders],
            "route": [],
            "distance": 0.0,
            "eta_ticks": None,
        }
        if order.rider_id is not None:
            rider = self.get_rider(order.rider_id)
            route = self.planner.plan_route(
                rider.location, [order.restaurant_pos, order.customer_pos]
            )
            distance = PathPlanner.route_length(route)
            eta = math.ceil(distance / rider.speed) if rider.speed > 0 else None
            result.update(
                rider=rider,
                route=route,
                distance=float(distance),
                eta_ticks=eta,
            )
        return result

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def tick(self):
        """Advance the simulation by one unit of time.

        Order of operations: increment clock, recruit, dispatch pending
        orders, move every rider, then verify consistency.

        Returns:
            list[Rider]: Riders recruited during this tick.
        """
        self.current_tick = self.current_tick + 1
        created = self.recruit_if_needed()
        self.order_manager.dispatch_pending()
        for rider in list(self.riders):
            rider.move()
        issues = self.check_consistency(repair=True)
        for issue in issues:
            LOGGER.warning("Consistency issue repaired: %s", issue)
        return created

    def check_consistency(self, repair=True):
        """Verify rider and order state consistency.

        Args:
            repair: When True, inconsistent states are corrected in place.

        Returns:
            list[str]: Descriptions of the problems found.
        """
        issues = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)

            in_progress = rider.current_order()
            if in_progress is None:
                if rider.state != STATE_IDLE:
                    issues.append(
                        f"rider {rider.rider_id} in state {rider.state} "
                        "without an order in progress"
                    )
                    if repair:
                        rider.state = STATE_IDLE
            else:
                expected = (
                    STATE_DELIVERING
                    if in_progress.status == ORDER_DELIVERING
                    else STATE_PICKING_UP
                )
                if rider.state != expected:
                    issues.append(
                        f"rider {rider.rider_id} state {rider.state} does not "
                        f"match order {in_progress.id} ({in_progress.status})"
                    )
                    if repair:
                        rider.state = expected

        if not isinstance(globalvar.get_value("funds"), int):
            issues.append("funds is not an integer")
            if repair:
                self.funds = 0
        return issues

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def to_dict(self):
        """Return a JSON-serialisable snapshot of the system state."""
        return {
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "distance_travelled": r.distance_travelled,
                    "order_ids": [o.id for o in r.orders],
                    "log": r.log,
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in self.order_manager.orders],
        }

    def save_snapshot(self, path):
        """Write the system state to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        LOGGER.info("Snapshot saved to %s", path)


def init_system():
    """Initialise global state and return a ready SystemManager.

    Returns:
        SystemManager: The initialised system manager.
    """
    globalvar._init()
    return SystemManager()
