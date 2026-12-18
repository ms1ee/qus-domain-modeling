"""System management: funds, rider fleet, order submission and main ticks."""

import json
import logging
import math

import globalvar
from config import SETTINGS
from order import OrderManager, find_best_rider_for_order
from path_planner import PathPlanner
from rider import IDLE, STATE_NAMES, Rider

logger = logging.getLogger(__name__)


def init_system():
    """Initialise global state: funds, empty rider list, counters and flags.

    Resets every global variable to its startup value.
    """
    globalvar._init()
    globalvar.set_value("funds", SETTINGS["initial_funds"])
    logger.info("System initialised with funds=%d", SETTINGS["initial_funds"])


class SystemManager:
    """Core coordinator for funds, riders, orders and simulated time."""

    def get_funds(self):
        """Return the current system funds.

        Returns:
            int: Fund balance (may be negative).
        """
        return globalvar.get_value("funds")

    def add_funds(self, amount):
        """Add (or subtract, if negative) an amount from system funds.

        Args:
            amount (int): Signed amount to add.
        """
        globalvar.set_value("funds", self.get_funds() + int(amount))

    def riders(self):
        """Return the live rider list.

        Returns:
            list[Rider]: Active riders.
        """
        return globalvar.get_value("riders")

    def get_rider(self, rider_id):
        """Find a rider by identifier.

        Args:
            rider_id (int): Rider identifier.

        Returns:
            Rider | None: The matching rider, if any.
        """
        for rider in self.riders():
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_riders(self):
        """Return riders that are idle and have no queued orders.

        Returns:
            list[Rider]: Available riders.
        """
        return [r for r in self.riders() if r.state == IDLE and not r.orders]

    def is_running(self):
        """Return whether the main loop should keep running.

        Returns:
            bool: Running flag.
        """
        return bool(globalvar.get_value("running"))

    def stop(self):
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)

    def current_time(self):
        """Return the simulated tick counter.

        Returns:
            int: Current tick.
        """
        return globalvar.current_time()

    def can_recruit(self):
        """Return whether a new rider can be recruited right now.

        Returns:
            bool: True if funds cover the recruitment cost and the fleet is
            below its maximum size.
        """
        return (
            self.get_funds() >= SETTINGS["recruit_cost"]
            and len(self.riders()) < SETTINGS["max_riders"]
        )

    def recruit_rider(self):
        """Recruit a new rider, deducting the recruitment cost.

        Returns:
            Rider: The newly created rider.

        Raises:
            RuntimeError: If recruitment is not currently allowed.
        """
        if not self.can_recruit():
            raise RuntimeError("Cannot recruit: insufficient funds or fleet full")
        self.add_funds(-SETTINGS["recruit_cost"])
        counter = globalvar.get_value("rider_id_counter") + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders().append(rider)
        logger.info("Recruited rider %d", rider.rider_id)
        return rider

    def remove_rider(self, rider_id):
        """Remove an idle rider with no orders from the fleet.

        Args:
            rider_id (int): Identifier of the rider to remove.

        Returns:
            bool: True if removed, False if not found or still busy.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.state != IDLE or rider.orders:
            return False
        self.riders().remove(rider)
        logger.info("Removed rider %d", rider_id)
        return True

    def submit_order(self, coords):
        """Create an order, recruit if needed, and assign it to a rider.

        Args:
            coords (list[int]): [restaurant_x, restaurant_y, customer_x,
                customer_y].

        Returns:
            dict: Result with keys "order", "restaurant", "customer",
            "new_rider" (bool), "rider_id", "speed", "route" (list of
            points) and "eta_ticks".

        Raises:
            ValueError: If the coordinates are invalid.
            RuntimeError: If no rider can be assigned.
        """
        order = OrderManager.create_order(coords)

        recruited = False
        needs_rider = not self.idle_riders() or len(self.riders()) < SETTINGS["min_riders"]
        if needs_rider and self.can_recruit():
            self.recruit_rider()
            recruited = True

        rider = find_best_rider_for_order(order)
        if rider is None:
            raise RuntimeError("No rider is available to take this order")

        OrderManager.assign_order(order, rider)

        to_pickup = PathPlanner.plan(rider.position, order.res_pos)
        to_customer = PathPlanner.plan(order.res_pos, order.cus_pos)
        route = to_pickup + to_customer
        total = len(rider.path) + len(route)
        eta = math.ceil(total / rider.speed) if rider.speed else total

        return {
            "order": order,
            "restaurant": order.res_pos,
            "customer": order.cus_pos,
            "new_rider": recruited,
            "rider_id": rider.rider_id,
            "speed": rider.speed,
            "route": route,
            "eta_ticks": eta,
        }

    def tick(self):
        """Advance simulated time by one unit and move every rider.

        Exceptions raised by an individual rider are logged and the rider's
        route is reset so that the rest of the system keeps running.
        """
        globalvar.set_value("time", self.current_time() + 1)
        for rider in list(self.riders()):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recover from any rider fault
                logger.exception("Rider %d failed; resetting route", rider.rider_id)
                try:
                    rider.reset_route()
                except Exception:  # noqa: BLE001
                    rider.state = IDLE
                    rider.path.clear()

    def run_ticks(self, count):
        """Advance simulated time by a number of ticks.

        Args:
            count (int): Number of ticks to run (non-negative).
        """
        for _ in range(count):
            self.tick()

    def check_consistency(self):
        """Verify internal state consistency.

        Returns:
            list[str]: Human-readable issues; an empty list means consistent.
        """
        issues = []
        if not isinstance(self.get_funds(), int):
            issues.append("System funds are not an integer")

        seen = set()
        for rider in self.riders():
            if rider.rider_id in seen:
                issues.append(f"Duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            if rider.state not in STATE_NAMES:
                issues.append(f"Rider {rider.rider_id} has invalid state {rider.state}")
            if rider.state == IDLE and rider.path:
                issues.append(f"Idle rider {rider.rider_id} still has a route")
            if rider.state != IDLE and not rider.orders:
                issues.append(f"Rider {rider.rider_id} is busy without orders")
            for order in rider.orders:
                if order.status == "completed":
                    issues.append(f"Completed order {order.id} still on rider {rider.rider_id}")
                if order.rider_id != rider.rider_id:
                    issues.append(f"Order {order.id} rider mismatch on rider {rider.rider_id}")
        return issues

    def save_state(self, path):
        """Persist system parameters, riders and order history as JSON.

        Args:
            path (str): Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "settings": dict(SETTINGS),
            "time": self.current_time(),
            "funds": self.get_funds(),
            "rider_id_counter": globalvar.get_value("rider_id_counter"),
            "riders": [rider.to_dict() for rider in self.riders()],
            "orders": [order.to_dict() for order in globalvar.get_value("orders")],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)
