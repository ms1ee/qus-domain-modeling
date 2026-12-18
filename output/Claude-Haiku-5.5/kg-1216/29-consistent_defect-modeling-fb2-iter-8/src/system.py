"""System manager: funds, rider recruitment, order intake and ticks."""

from typing import List, Optional, Tuple

import globalvar
from order import dispatch_order
from order_model import Order, STATUS_CREATED
from rider import Rider

RECRUIT_MIN_FUNDS = 300
RECRUIT_COST = 500


def init_system() -> None:
    """Initialize all global system parameters to their defaults."""
    globalvar._init()


class SystemManager:
    """Core manager for funds, riders, orders and simulated time.

    All state lives in the ``globalvar`` store; this class provides
    behaviour on top of it.
    """

    # ------------------------------------------------------------------
    # State accessors
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system funds."""
        return globalvar.get_value("funds")

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic rider list."""
        return globalvar.get_value("riders")

    @property
    def orders(self) -> List[Order]:
        """All orders created in this session."""
        return globalvar.get_value("orders")

    @property
    def simulated_time(self) -> int:
        """Current simulated tick."""
        return globalvar.get_value("simulated_time")

    @property
    def rider_id_counter(self) -> int:
        """Last issued rider ID."""
        return globalvar.get_value("rider_id_counter")

    def is_running(self) -> bool:
        """Return the running state of the main loop."""
        return bool(globalvar.get_value("running_state"))

    def stop(self) -> None:
        """Request that the main loop terminate."""
        globalvar.set_value("running_state", False)

    # ------------------------------------------------------------------
    # Riders
    # ------------------------------------------------------------------
    def create_rider(self) -> Rider:
        """Create a new rider with an auto-incremented ID and add it to the list."""
        new_id = self.rider_id_counter + 1
        globalvar.set_value("rider_id_counter", new_id)
        rider = Rider(new_id)
        self.riders.append(rider)
        return rider

    def idle_rider_count(self) -> int:
        """Number of riders with no active order."""
        return sum(1 for rider in self.riders if rider.is_idle())

    def pending_order_count(self) -> int:
        """Number of orders still waiting for a rider."""
        return sum(1 for order in self.orders if order.status == STATUS_CREATED)

    def recruit_if_needed(self) -> Optional[Rider]:
        """Recruit one rider when funds allow and demand exceeds idle riders.

        Trigger: funds >= 300 and pending orders > idle riders.
        Cost: 500 deducted from funds.

        Returns:
            The newly created Rider, or None if no recruitment happened.
        """
        if self.funds < RECRUIT_MIN_FUNDS:
            return None
        if self.pending_order_count() <= self.idle_rider_count():
            return None
        self.funds = self.funds - RECRUIT_COST
        return self.create_rider()

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------
    def submit_order(self, res_pos, cus_pos) -> Tuple[Order, Optional[Rider], bool]:
        """Create an order, possibly recruit a rider, and dispatch it.

        Args:
            res_pos: [restaurant_x, restaurant_y].
            cus_pos: [customer_x, customer_y].

        Returns:
            (order, assigned_rider_or_None, recruited_flag)
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        recruited = self.recruit_if_needed() is not None
        rider = dispatch_order(order)
        return order, rider, recruited

    def dispatch_pending(self) -> None:
        """Try to dispatch every order that is still waiting for a rider."""
        for order in list(self.orders):
            if order.status != STATUS_CREATED:
                continue
            self.recruit_if_needed()
            dispatch_order(order)

    # ------------------------------------------------------------------
    # Time
    # ------------------------------------------------------------------
    def tick(self, count: int = 1) -> None:
        """Advance the simulation by ``count`` ticks.

        Each tick: retry pending dispatches, then move every rider once.
        A failing rider is logged and skipped so one fault cannot halt
        the whole simulation.
        """
        import logging
        logger = logging.getLogger(__name__)
        for _ in range(max(0, int(count))):
            globalvar.set_value("simulated_time", self.simulated_time + 1)
            self.dispatch_pending()
            for rider in self.riders:
                try:
                    rider.move()
                except Exception:  # error recovery: keep the system running
                    logger.exception("rider %s failed to move", rider.rider_id)
