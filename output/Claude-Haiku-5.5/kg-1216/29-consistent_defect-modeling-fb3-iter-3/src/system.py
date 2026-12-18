"""System manager: funds, rider recruitment, simulation ticks and persistence."""

import json
import logging

import config
import globalvar
from order import OrderManager
from rider import Rider

logger = logging.getLogger(__name__)

IDLE = Rider.IDLE


class SystemManager:
    """Core coordinator for funds, riders, orders and simulated time.

    Global state lives in ``globalvar`` so every module sees the same values.

    Attributes:
        order_manager (OrderManager): Owns all orders.
    """

    def __init__(self):
        """Create the system manager using the current global variables."""
        self.order_manager = OrderManager()

    @property
    def funds(self):
        """int: Current system funds (may be negative)."""
        return globalvar.get_value("funds")

    @funds.setter
    def funds(self, value):
        """Set system funds.

        Args:
            value (int): New fund balance.
        """
        globalvar.set_value("funds", int(value))

    @property
    def riders(self):
        """list[Rider]: The live rider list."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def running_state(self):
        """bool: True while the main loop should keep running."""
        return bool(globalvar.get_value("running_state"))

    @property
    def simulated_time(self):
        """int: Current simulated tick."""
        return globalvar.get_value("simulated_time")

    @simulated_time.setter
    def simulated_time(self, value):
        """Set the simulated tick.

        Args:
            value (int): New tick value.
        """
        globalvar.set_value("simulated_time", int(value))

    def stop(self):
        """Request that the main loop terminate."""
        globalvar.set_value("running_state", False)
        logger.info("Simulation stop requested")

    def idle_riders(self):
        """Return riders that are idle.

        Returns:
            list[Rider]: Idle riders.
        """
        return [rider for rider in self.riders if rider.state == IDLE]

    def create_rider(self):
        """Create a rider with an auto-incremented id and add it to the list.

        Returns:
            Rider: The new rider.
        """
        new_id = globalvar.get_value("rider_id_counter") + 1
        globalvar.set_value("rider_id_counter", new_id)
        rider = Rider(new_id)
        self.riders.append(rider)
        logger.info("Rider %s recruited", new_id)
        return rider

    def should_recruit(self):
        """Return True when a new rider should be recruited.

        Recruitment happens when funds are at least the minimum and the number
        of pending orders exceeds the number of idle riders.

        Returns:
            bool: Recruitment decision.
        """
        return (self.funds >= config.get("recruit_min_funds")
                and self.order_manager.pending_count() > len(self.idle_riders()))

    def try_recruit(self):
        """Recruit a rider if the recruitment rule holds.

        Returns:
            Rider or None: The new rider, or None if no recruitment happened.
        """
        if not self.should_recruit():
            return None
        self.funds = self.funds - config.get("recruit_cost")
        return self.create_rider()

    def dispatch_order(self, order):
        """Recruit if needed, then assign the order to the best rider.

        Args:
            order (Order): Pending order.

        Returns:
            tuple[Rider or None, bool]: Assigned rider (or None) and whether a
            new rider was recruited.
        """
        recruited = self.try_recruit()
        rider = self.order_manager.assign(order)
        return rider, recruited is not None

    def submit_order(self, res_pos, cus_pos):
        """Create an order from user coordinates and dispatch it.

        Args:
            res_pos (tuple[int, int]): Restaurant coordinate.
            cus_pos (tuple[int, int]): Customer coordinate.

        Returns:
            tuple[Order, Rider or None, bool]: The order, the assigned rider
            (or None if still pending) and whether a rider was recruited.
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        rider, new_rider = self.dispatch_order(order)
        return order, rider, new_rider

    def tick(self):
        """Advance the simulation by one unit of time.

        Increments the clock, moves every rider one tick, and retries dispatch
        for any orders still pending.
        """
        self.simulated_time = self.simulated_time + 1
        for rider in list(self.riders):
            rider.move()
        for order in list(self.order_manager.pending):
            self.dispatch_order(order)

    def check_consistency(self, repair=False):
        """Verify rider and order state consistency.

        Args:
            repair (bool): When True, fix rider states that contradict their
                order lists.

        Returns:
            list[str]: Descriptions of issues found (empty when consistent).
        """
        issues = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append("Duplicate rider id %s" % rider.rider_id)
            seen_ids.add(rider.rider_id)
            if rider.state not in (0, 1, 2):
                issues.append("Rider %s has invalid state %s" % (rider.rider_id, rider.state))
            active = rider.active_orders()
            if rider.state == IDLE and active:
                issues.append("Rider %s is idle but has %d active order(s)"
                              % (rider.rider_id, len(active)))
                if repair:
                    rider.state = Rider.PICKING_UP
            if rider.state != IDLE and not active:
                issues.append("Rider %s is busy without active orders" % rider.rider_id)
                if repair:
                    rider.state = IDLE
        if not isinstance(self.funds, int):
            issues.append("Funds is not an integer")
        return issues

    def save_state(self, path):
        """Write the system state (settings, riders and orders) to JSON.

        Args:
            path (str): Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "funds": self.funds,
            "simulated_time": self.simulated_time,
            "rider_id_counter": globalvar.get_value("rider_id_counter"),
            "settings": dict(config.SETTINGS),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)


def init_system():
    """Initialise global variables and return a ready SystemManager.

    Returns:
        SystemManager: The initialised system manager.
    """
    globalvar._init()
    globalvar.set_value("funds", config.get("initial_funds"))
    manager = SystemManager()
    logger.info("System initialised with funds %s", manager.funds)
    return manager
