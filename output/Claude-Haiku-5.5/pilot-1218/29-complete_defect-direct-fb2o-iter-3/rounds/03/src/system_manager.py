"""Core manager for funds, riders, orders and the simulation clock."""

import json
import logging

import config
import globalvar
from order import OrderManager
from path_planner import PathPlanner
from rider import DELIVERING, IDLE, PICKING_UP, Rider

logger = logging.getLogger("dispatch.system")


class SystemManager:
    """Coordinates the simulation: recruitment, order intake and ticks."""

    def __init__(self):
        """Create the manager with its order manager."""
        self.order_manager = OrderManager()

    # ----------------------------------------------------------- accessors
    @property
    def riders(self):
        """Return the list of riders."""
        return globalvar.get_value("riders")

    @property
    def orders(self):
        """Return the list of all orders."""
        return globalvar.get_value("orders")

    @property
    def tick_count(self):
        """Return the current simulated tick."""
        return globalvar.get_value("tick", 0)

    @property
    def funds(self):
        """Return the current system funds."""
        return globalvar.get_value("funds", 0)

    @funds.setter
    def funds(self, value):
        """Set the system funds to an integer value."""
        globalvar.set_value("funds", int(value))

    # ------------------------------------------------------------- riders
    def create_rider(self):
        """Create a new idle rider with an auto-incremented ID.

        Returns:
            The created Rider.
        """
        counter = (globalvar.get_value("rider_id_counter", 0) or 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        logger.info("Rider %d recruited.", rider.rider_id)
        return rider

    def find_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id):
        """Remove an idle rider that holds no orders.

        Returns:
            True if the rider was removed, otherwise False.
        """
        rider = self.find_rider(rider_id)
        if rider is None or rider.state != IDLE or rider.orders:
            return False
        self.riders.remove(rider)
        logger.info("Rider %d removed.", rider_id)
        return True

    def recruit_if_needed(self):
        """Recruit a rider when funds reach the recruitment threshold.

        The hiring cost is deducted from the funds.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        if len(self.riders) >= int(config.PARAMS["max_riders"]):
            return None
        if self.funds < int(config.PARAMS["recruit_threshold"]):
            return None
        self.funds = self.funds - int(config.PARAMS["hire_cost"])
        return self.create_rider()

    # ------------------------------------------------------------- orders
    def submit_order(self, res_pos, cus_pos):
        """Create an order, recruit if needed, and assign it.

        Args:
            res_pos: ``[x, y]`` restaurant location (0-800).
            cus_pos: ``[x, y]`` customer location (0-800).

        Returns:
            Dictionary with keys:
                ``order``: the Order.
                ``new_rider``: newly recruited Rider or None.
                ``rider``: assigned Rider or None (order stays pending).
                ``route``: list of waypoints starting at the rider position,
                    or None when pending.
                ``eta``: estimated ticks to delivery, or None when pending.
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        new_rider = self.recruit_if_needed()
        rider = self.order_manager.assign(order)

        route = None
        eta = None
        if rider is not None:
            leg = PathPlanner.plan_route(rider.position, [order.res_pos, order.cus_pos])
            leg_length = PathPlanner.path_length(rider.position, leg)
            queued = sum(o.distance for o in rider.orders if o is not order)
            eta = PathPlanner.estimate_ticks(queued + leg_length, rider.speed)
            route = [rider.position] + leg
        return {
            "order": order,
            "new_rider": new_rider,
            "rider": rider,
            "route": route,
            "eta": eta,
        }

    # --------------------------------------------------------------- clock
    def tick(self):
        """Advance the simulation by one unit of time.

        Steps performed in order: increment the clock, recruit riders if
        funds allow, assign pending orders, move every rider and settle any
        completed deliveries.

        Returns:
            List of Orders completed during this tick.
        """
            
        globalvar.set_value("tick", self.tick_count + 1)
        self.recruit_if_needed()
        self.order_manager.assign_pending()

        completed = []
        for rider in list(self.riders):
            others = {
                other.position
                for other in self.riders
                if other is not rider and other.state != IDLE
            }
            done = rider.move(others)
            if done is not None:
                self.funds = self.funds + self.order_manager.settle(done)
                completed.append(done)
        return completed

    # --------------------------------------------------------- consistency
    def check_consistency(self):
        """Detect and repair inconsistent rider and order state.

        Returns:
            List of human-readable descriptions of repairs made.
        """
        repairs = []
        for rider in self.riders:
            live_orders = [o for o in rider.orders if o.status != "completed"]
            if len(live_orders) != len(rider.orders):
                rider.orders = live_orders
                repairs.append(f"Rider {rider.rider_id}: removed completed orders.")
            if rider.state == IDLE and rider.path:
                rider.path = []
                repairs.append(f"Rider {rider.rider_id}: cleared stale route.")
            if rider.state in (PICKING_UP, DELIVERING) and not rider.orders:
                rider.state = IDLE
                rider.path = []
                repairs.append(f"Rider {rider.rider_id}: reset to idle.")
        return repairs

    # ---------------------------------------------------------- persistence
    def to_dict(self):
        """Return the full simulator state as a JSON-serialisable dict."""
        return {
            "parameters": dict(config.PARAMS),
            "tick": self.tick_count,
            "funds": self.funds,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.orders],
        }

    def save(self, path):
        """Write the simulator state to ``path`` as JSON.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("State saved to %s.", path)
