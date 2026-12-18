"""System manager: funds, rider recruitment, order intake, and the tick loop."""

import logging

import globalvar
from order import OrderManager
from rider import Rider, STATE_IDLE

logger = logging.getLogger(__name__)

START_FUNDS = 0
RECRUIT_THRESHOLD = 300
RECRUIT_COST = 300
ORDER_FEE = 120


class DispatchError(Exception):
    """Raised when an order cannot be dispatched."""


class SystemManager:
    """Core coordinator for funds, riders, orders, and simulated time.

    Attributes:
        funds: Current system funds (integer, may be negative).
        rider_id_counter: Last rider ID issued.
        running_state: True while the main loop should keep running.
        current_tick: Number of simulated ticks elapsed.
        order_manager: The OrderManager owned by this system.
    """

    def __init__(self, funds=START_FUNDS):
        """Create the system manager.

        Args:
            funds: Initial system funds.
        """
        self.funds = int(funds)
        self.rider_id_counter = 0
        self.running_state = True
        self.current_tick = 0
        self.order_manager = OrderManager()
        globalvar.set_value("riders", [])
        globalvar.set_value("current_tick", 0)

    @property
    def riders(self):
        """Return the dynamic list of riders."""
        return globalvar.get_value("riders")

    def check_recruitment(self):
        """Recruit riders while funds are at or above the threshold.

        Each recruit costs ``RECRUIT_COST``.

        Returns:
            List of newly recruited Rider objects (possibly empty).
        """
        added = []
        while self.funds >= RECRUIT_THRESHOLD:
            self.funds -= RECRUIT_COST
            self.rider_id_counter += 1
            rider = Rider(self.rider_id_counter)
            self.riders.append(rider)
            added.append(rider)
            logger.info("Recruited rider #%d", rider.rider_id)
        return added

    def submit_order(self, restaurant_pos, customer_pos):
        """Create an order, collect its fee, and assign a rider.

        Args:
            restaurant_pos: Restaurant location ``(x, y)``.
            customer_pos: Customer location ``(x, y)``.

        Returns:
            Tuple ``(order, rider, new_riders)``.

        Raises:
            DispatchError: If no rider is available.
        """
        order = self.order_manager.create_order(
            restaurant_pos, customer_pos, self.current_tick)
        self.funds += ORDER_FEE
        new_riders = self.check_recruitment()
        rider = self.order_manager.assign_order(order)
        if rider is None:
            self.funds -= ORDER_FEE
            raise DispatchError(
                "No rider is available for this order. Funds must reach "
                "%d to recruit a rider." % RECRUIT_THRESHOLD)
        return order, rider, new_riders

    def tick(self):
        """Advance the simulation by one tick and move every rider.

        If a rider raises an exception, its state is reset to idle so that
        the rest of the simulation keeps running.
        """
        self.current_tick += 1
        globalvar.set_value("current_tick", self.current_tick)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - recovery path
                logger.exception("Rider #%d failed; resetting state",
                                 rider.rider_id)
                rider.state = STATE_IDLE
                rider.path = []

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "current_tick": self.current_tick,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.order_list],
        }


def init_system():
    """Initialise global state and create the system manager.

    Resets the global store and creates a SystemManager with zero funds.
    The rider list starts empty; riders are recruited only when funds reach
    the recruitment threshold.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    system = SystemManager()
    globalvar.set_value("system", system)
    return system
