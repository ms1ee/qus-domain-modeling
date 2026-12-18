"""System management: funds, rider recruitment, and the simulation clock."""

import logging

import config
import globalvar
from order import OrderManager
from rider import Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Coordinates funds, riders, orders and the simulation tick loop.

    Attributes:
        order_manager: OrderManager used for order creation and assignment.
    """

    def __init__(self):
        """Create a manager bound to the current global state."""
        self.order_manager = OrderManager()

    @property
    def funds(self):
        """Return the current system funds (integer, may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @property
    def riders(self):
        """Return the live list of riders."""
        return globalvar.get_value("riders", [])

    @property
    def current_tick(self):
        """Return the current simulated tick."""
        return int(globalvar.get_value("tick", 0))

    @property
    def running(self):
        """Return the system running flag."""
        return bool(globalvar.get_value("running", True))

    def stop(self):
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)

    def add_funds(self, amount):
        """Adjust system funds by ``amount`` (may be negative).

        Args:
            amount: Integer amount to add.
        """
        globalvar.set_value("funds", self.funds + int(amount))

    def spawn_rider(self):
        """Create a new idle rider with a unique ID and register it.

        Returns:
            The newly created Rider.
        """
        rider_id = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id)
        self.riders.append(rider)
        logger.info("Recruited rider %s", rider_id)
        return rider

    def check_recruitment(self):
        """Recruit riders while funds are at or above the threshold.

        Each recruitment costs ``RECRUIT_COST``.

        Returns:
            True if at least one rider was recruited, otherwise False.
        """
        recruited = False
        while self.funds >= config.RECRUIT_THRESHOLD:
            self.add_funds(-config.RECRUIT_COST)
            self.spawn_rider()
            recruited = True
        return recruited

    def tick(self):
        """Advance the simulation by one tick.

        Every rider moves once, then recruitment is checked because deliveries
        may have changed the funds.

        Returns:
            The new current tick.
        """
        globalvar.set_value("tick", self.current_tick + 1)
        for rider in list(self.riders):
            rider.move()
        self.check_recruitment()
        return self.current_tick

    def run_until_complete(self, order, max_ticks=None):
        """Run ticks until ``order`` is completed.

        Args:
            order: The Order to wait for.
            max_ticks: Safety limit on elapsed ticks.

        Returns:
            Number of ticks elapsed.

        Raises:
            RuntimeError: If the order does not complete within the limit.
        """
        limit = max_ticks or config.MAX_TICKS_PER_ORDER
        start = self.current_tick
        while order.status != "completed":
            if self.current_tick - start >= limit:
                raise RuntimeError(
                    f"Order #{order.id} did not complete within {limit} ticks")
            self.tick()
        return self.current_tick - start

    def process_order(self, res_pos, cus_pos):
        """Create, assign and fulfil an order.

        Recruitment is checked first so a new rider may take the order. The
        simulation then runs until the order is delivered.

        Args:
            res_pos: Restaurant coordinate ``[x, y]``.
            cus_pos: Customer coordinate ``[x, y]``.

        Returns:
            Dictionary with keys ``order``, ``rider``, ``new_rider`` (bool)
            and ``ticks`` (elapsed simulation ticks).

        Raises:
            ValueError: If coordinates are invalid.
            RuntimeError: If no rider can be assigned or the order times out.
        """
        before = len(self.riders)
        self.check_recruitment()
        order = self.order_manager.create_order(res_pos, cus_pos)
        rider = self.order_manager.assign_order(order)
        if rider is None:
            self.spawn_rider()
            rider = self.order_manager.assign_order(order)
        if rider is None:
            raise RuntimeError("No rider available for the order")
        new_rider = len(self.riders) > before
        ticks = self.run_until_complete(order)
        return {"order": order, "rider": rider,
                "new_rider": new_rider, "ticks": ticks}


def init_system():
    """Initialise global state and return a ready SystemManager.

    Resets global variables, sets the starting funds, and recruits the
    first rider because the starting funds meet the recruitment threshold.

    Returns:
        A SystemManager instance.
    """
    globalvar._init()
    globalvar.set_value("funds", config.INITIAL_FUNDS)
    manager = SystemManager()
    manager.check_recruitment()
    return manager
