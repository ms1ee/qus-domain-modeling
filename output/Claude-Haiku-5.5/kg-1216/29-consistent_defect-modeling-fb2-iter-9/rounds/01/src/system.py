"""Core system manager: funds, riders, recruitment, ticks and persistence."""

import json
import logging

import globalvar
from grid import GridMap
from order import OrderManager
from path_planner import PathPlanner
from rider import DELIVERING, IDLE, PICKING_UP, Rider

logger = logging.getLogger("dispatch.system")


class SystemManager:
    """Manages funds, riders, orders and the simulation clock.

    Attributes:
        grid_map: The 800x800 ``GridMap``.
        order_manager: The ``OrderManager`` handling orders.
        path_planner: The ``PathPlanner`` used for routes.
    """

    def __init__(self):
        """Create the manager using the current global state."""
        self.grid_map = GridMap()
        self.order_manager = OrderManager()
        self.path_planner = PathPlanner(self.grid_map)

    # ----- global state accessors -------------------------------------
    @property
    def funds(self):
        """Current system funds (may be negative)."""
        return globalvar.get_value("funds")

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def rider_id_counter(self):
        """Last rider ID handed out."""
        return globalvar.get_value("rider_id_counter")

    @property
    def is_running(self):
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("is_running"))

    def stop(self):
        """Request the main loop to stop."""
        globalvar.set_value("is_running", False)

    @property
    def tick(self):
        """Current simulated time."""
        return globalvar.get_value("tick") or 0

    @property
    def riders(self):
        """The list of riders (dynamic array of ``Rider`` objects)."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def orders(self):
        """The list of all orders."""
        return self.order_manager.all_orders()

    # ----- rider management -------------------------------------------
    def idle_rider_count(self):
        """Return the number of riders without pending orders."""
        return sum(1 for rider in self.riders
                   if not rider.has_pending_orders())

    def add_rider(self):
        """Recruit a new rider, deducting the recruitment cost.

        Returns:
            The newly created ``Rider``.
        """
        new_id = (self.rider_id_counter or 0) + 1
        globalvar.set_value("rider_id_counter", new_id)
        cost = globalvar.get_value("recruit_cost") or 500
        self.funds = self.funds - cost
        rider = Rider(new_id)
        self.riders.append(rider)
        logger.info("recruited rider %s, funds now %s", new_id, self.funds)
        return rider

    def maybe_recruit(self, pending_count):
        """Recruit a rider if funds and demand allow it.

        Trigger: funds >= threshold and pending orders > idle riders.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            The new ``Rider`` if one was recruited, otherwise ``None``.
        """
        threshold = globalvar.get_value("recruit_threshold") or 300
        if self.funds >= threshold and pending_count > self.idle_rider_count():
            return self.add_rider()
        return None

    # ----- order handling ----------------------------------------------
    def submit_order(self, res_x, res_y, cus_x, cus_y):
        """Create an order, possibly recruit a rider, and assign the order.

        Args:
            res_x: Restaurant x coordinate.
            res_y: Restaurant y coordinate.
            cus_x: Customer x coordinate.
            cus_y: Customer y coordinate.

        Returns:
            A dictionary with keys ``"order"`` (``Order``), ``"new_rider"``
            (``Rider`` recruited for this order, or ``None``) and ``"rider"``
            (``Rider`` the order was assigned to, or ``None``).
        """
        order = self.order_manager.create_order(res_x, res_y, cus_x, cus_y)
        pending = len(self.order_manager.unassigned_orders())
        new_rider = self.maybe_recruit(pending)
        rider = self.order_manager.assign(order)
        return {"order": order, "new_rider": new_rider, "rider": rider}

    def step(self):
        """Advance the simulation by one tick.

        Each rider's ``move()`` is called. Exceptions in a single rider are
        logged and that rider's state is repaired so the simulation continues.

        Returns:
            The number of orders completed during this tick.
        """
        before = len(self.order_manager.completed_orders())
        globalvar.set_value("tick", self.tick + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recover per rider
                logger.exception("error moving rider %s", rider.rider_id)
                self._repair_rider(rider)
        return len(self.order_manager.completed_orders()) - before

    def _repair_rider(self, rider):
        """Bring a rider's state in line with its pending orders."""
        if not rider.has_pending_orders():
            rider.state = IDLE
        elif rider.state == IDLE:
            rider.state = PICKING_UP
        elif rider.state == DELIVERING and \
                rider.current_order().status != "picked_up":
            rider.state = PICKING_UP

    # ----- consistency and persistence ---------------------------------
    def check_consistency(self, repair=True):
        """Check system invariants and optionally repair violations.

        Args:
            repair: If True, inconsistencies are corrected in place.

        Returns:
            A list of human-readable descriptions of the issues found.
        """
        issues = []
        ids = [rider.rider_id for rider in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider IDs detected")
        if ids and (self.rider_id_counter or 0) < max(ids):
            issues.append("rider ID counter behind existing riders")
            if repair:
                globalvar.set_value("rider_id_counter", max(ids))

        for rider in self.riders:
            if not self.grid_map.contains(rider.x, rider.y):
                issues.append(f"rider {rider.rider_id} outside map")
                if repair:
                    rider.x = self.grid_map.clamp(rider.x)
                    rider.y = self.grid_map.clamp(rider.y)
            has_pending = rider.has_pending_orders()
            if rider.state == IDLE and has_pending:
                issues.append(f"rider {rider.rider_id} idle with orders")
                if repair:
                    rider.state = PICKING_UP
            if rider.state != IDLE and not has_pending:
                issues.append(f"rider {rider.rider_id} busy without orders")
                if repair:
                    rider.state = IDLE

        for order in self.order_manager.all_orders():
            if order.status == "assigned":
                owner = next((r for r in self.riders
                              if order in r.orders), None)
                if owner is None:
                    issues.append(f"order {order.id} assigned to no rider")
                    if repair:
                        order.rider_id = None
                        order.status = "created"
        return issues

    def snapshot(self):
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "funds": self.funds,
            "tick": self.tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.orders],
        }

    def save_state(self, path):
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        logger.info("state saved to %s", path)


def init_system():
    """Initialise global variables and return a new ``SystemManager``.

    Returns:
        A ``SystemManager`` with funds 1000, no riders, rider ID counter 0,
        the running state set to True and tick 0.
    """
    globalvar._init()
    return SystemManager()
