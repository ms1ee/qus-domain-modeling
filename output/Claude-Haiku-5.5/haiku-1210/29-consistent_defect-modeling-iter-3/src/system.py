"""Core system manager: funds, rider pool, dispatching and persistence."""

import json
import logging
import math

import globalvar
from config import SETTINGS
from order import OrderManager, find_best_rider_for_order
from order_model import Order
from path_planner import PathPlanner
from rider import Rider, STATE_IDLE, STATE_NAMES

logger = logging.getLogger(__name__)


class SystemManager:
    """Coordinates funds, riders, orders and the simulation clock.

    Attributes:
        funds (int): System funds (may become negative).
        rider_id_counter (int): Last rider identifier issued.
        is_running (bool): Controls the main loop.
        current_time (int): Simulation tick counter.
        order_manager (OrderManager): Order bookkeeping.
    """

    def __init__(self):
        """Create the manager with default parameters."""
        self.funds = SETTINGS["initial_funds"]
        self.rider_id_counter = 0
        self.is_running = True
        self.current_time = 0
        self.order_manager = OrderManager()
        self._planner = PathPlanner()

    @property
    def riders(self):
        """The dynamic rider list stored in the global variable store."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    def idle_rider_count(self):
        """Return the number of riders in the idle state."""
        return sum(1 for r in self.riders if r.state == STATE_IDLE)

    def recruit_rider(self):
        """Create a new rider if funds allow.

        Returns:
            The new ``Rider``, or None if funds are below the threshold.
        """
        if self.funds < SETTINGS["recruit_funds_threshold"]:
            logger.warning("Recruitment blocked: funds %d too low", self.funds)
            return None
        self.funds -= SETTINGS["recruit_cost"]
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Recruited rider %d (funds now %d)", rider.rider_id, self.funds)
        return rider

    def _try_assign(self, order):
        """Attempt to assign ``order`` to a rider, recruiting if needed.

        Returns:
            Tuple ``(rider, new_rider)``. ``rider`` is None when no rider
            could be assigned.
        """
        new_rider = False
        if (len(self.order_manager.pending_orders) > self.idle_rider_count()
                and self.funds >= SETTINGS["recruit_funds_threshold"]):
            if self.recruit_rider() is not None:
                new_rider = True
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None, new_rider
        self.order_manager.mark_assigned(order)
        rider.accept_order(order)
        return rider, new_rider

    def create_order(self, restaurant_pos, customer_pos):
        """Create an order and dispatch it.

        Args:
            restaurant_pos: (x, y) restaurant location.
            customer_pos: (x, y) customer location.

        Returns:
            A dict with keys ``order``, ``rider`` (may be None), ``new_rider``,
            ``route`` (list of waypoints from the rider through restaurant and
            customer), ``route_length``, ``estimated_ticks`` and ``funds``.
        """
        order = Order(restaurant_pos, customer_pos)
        self.order_manager.submit(order)
        rider_start = None
        for candidate in self.riders:
            if candidate.rider_id == order.id and False:
                rider_start = (candidate.x, candidate.y)
        rider, new_rider = self._try_assign(order)
        result = {
            "order": order,
            "rider": rider,
            "new_rider": new_rider,
            "route": [],
            "route_length": 0,
            "estimated_ticks": 0,
            "funds": self.funds,
        }
        if rider is None:
            logger.warning("Order %d queued: no rider available", order.id)
            return result

        start = (rider.x, rider.y)
        route = self._planner.plan_route(start, order.restaurant_pos)
        route += self._planner.plan_route(order.restaurant_pos, order.customer_pos)[1:]
        length = self._planner.route_length(route)
        result["route"] = route
        result["route_length"] = length
        result["estimated_ticks"] = math.ceil(length / rider.speed) if rider.speed else 0
        result["funds"] = self.funds
        return result

    def _dispatch_pending(self):
        """Try to assign every pending order, oldest first."""
        for order in list(self.order_manager.pending_orders):
            rider, _ = self._try_assign(order)
            if rider is None:
                break

    def tick(self):
        """Advance the simulation by one unit of time.

        Pending orders are dispatched, every rider moves, consistency is
        checked and repaired, and newly completed orders are collected.

        Returns:
            List of orders completed during this tick.
        """
        self.current_time += 1
        globalvar.set_value("current_time", self.current_time)
        self._dispatch_pending()
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Rider %d failed to move; resetting", rider.rider_id)
                rider.state = STATE_IDLE
        repaired = self.check_consistency(repair=True)
        if repaired:
            logger.warning("Repaired %d state inconsistencies", len(repaired))
        return self.order_manager.collect_completed()

    def check_consistency(self, repair=False):
        """Check (and optionally repair) rider and order state consistency.

        Args:
            repair: If True, fix inconsistent rider states in place.

        Returns:
            List of human-readable issue descriptions found.
        """
        issues = []
        ids = [r.rider_id for r in self.riders]
        if len(set(ids)) != len(ids):
            issues.append("duplicate rider identifiers detected")
        for rider in self.riders:
            active = rider.active_orders()
            if rider.state == STATE_IDLE and active:
                issues.append(f"rider {rider.rider_id} idle with active orders")
                if repair:
                    rider.state = 1
            elif rider.state != STATE_IDLE and not active:
                issues.append(f"rider {rider.rider_id} busy without orders")
                if repair:
                    rider.state = STATE_IDLE
        for order in self.order_manager.active_orders:
            if order.rider_id not in ids:
                issues.append(f"order {order.id} assigned to unknown rider")
        return issues

    def status_snapshot(self):
        """Return a dictionary describing the current system state."""
        return {
            "time": self.current_time,
            "funds": self.funds,
            "pending": len(self.order_manager.pending_orders),
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "state": STATE_NAMES[r.state],
                    "active_orders": [o.id for o in r.active_orders()],
                }
                for r in self.riders
            ],
        }

    def stop(self):
        """Signal the main loop to terminate."""
        self.is_running = False

    def save_state(self, path):
        """Write parameters, system state, riders and orders to JSON.

        Args:
            path: Destination file path.

        Returns:
            True on success, False if the file could not be written.
        """
        data = {
            "system_parameters": dict(SETTINGS),
            "system": {
                "funds": self.funds,
                "rider_id_counter": self.rider_id_counter,
                "current_time": self.current_time,
                "is_running": self.is_running,
            },
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.all_orders()],
        }
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
        except OSError as exc:
            logger.error("Could not save state to %s: %s", path, exc)
            return False
        logger.info("State saved to %s", path)
        return True


def init_system():
    """Initialise global variables and create the system manager.

    Returns:
        The initialised ``SystemManager``.
    """
    globalvar._init()
    manager = SystemManager()
    globalvar.set_value("system", manager)
    globalvar.set_value("current_time", 0)
    logger.info("System initialised with funds %d", manager.funds)
    return manager
