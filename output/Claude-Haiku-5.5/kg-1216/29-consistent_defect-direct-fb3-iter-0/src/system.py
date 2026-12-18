"""System-level resource management: funds, rider recruitment and ticks."""

import logging

import globalvar
from order import OrderManager
from order_model import ORDER_ASSIGNED, ORDER_PENDING
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)


def init_system():
    """Initialise the global state with default parameters.

    Sets funds, empty rider list, rider ID counter at 0, running state True,
    tick at 0, and empty order queues.
    """
    globalvar._init()
    params = globalvar.get_value("params")
    globalvar.set_value("funds", params["initial_funds"])
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("pending_orders", [])
    globalvar.set_value("orders", [])
    logger.info("System initialised with funds=%s", params["initial_funds"])


class SystemManager:
    """Core manager for funds, riders, orders and the simulation clock."""

    def __init__(self):
        """Create a system manager operating on the global state."""
        self.order_manager = OrderManager()

    # ----- accessors -------------------------------------------------------
    @property
    def funds(self):
        """Current system fund balance."""
        return globalvar.get_value("funds")

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def riders(self):
        """List of all riders."""
        return globalvar.get_value("riders")

    @property
    def pending_orders(self):
        """List of orders waiting for assignment."""
        return globalvar.get_value("pending_orders")

    @property
    def current_tick(self):
        """Current simulated time."""
        return globalvar.get_value("tick") or 0

    def params(self):
        """Return the active parameter dictionary."""
        return globalvar.get_value("params")

    def apply_params(self, params):
        """Replace system parameters and reset funds to the configured value.

        Args:
            params (dict): Complete parameter mapping.
        """
        globalvar.set_value("params", params)
        self.funds = params["initial_funds"]

    def is_running(self):
        """Return True while the main loop should keep running."""
        return bool(globalvar.get_value("running"))

    def stop(self):
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)

    # ----- riders ----------------------------------------------------------
    def idle_riders(self):
        """Return riders that currently have no active orders."""
        return [r for r in self.riders if not r.active_orders()]

    def find_rider(self, rider_id):
        """Return the rider with ``rider_id`` or ``None``."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def should_recruit(self):
        """Return True when a new rider should be recruited.

        Condition: funds >= recruit minimum and pending orders > idle riders.
        """
        params = self.params()
        return (self.funds >= params["recruit_min_funds"]
                and len(self.pending_orders) > len(self.idle_riders()))

    def recruit_rider(self):
        """Create a new rider, deducting the recruitment cost.

        Returns:
            Rider: The newly recruited rider.
        """
        counter = (globalvar.get_value("rider_id_counter") or 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        self.funds = self.funds - self.params()["recruit_cost"]
        logger.info("Recruited rider %d; funds now %d", counter, self.funds)
        return rider

    def maybe_recruit(self):
        """Recruit one rider if the recruitment condition holds.

        Returns:
            Rider | None: The new rider, or ``None``.
        """
        if self.should_recruit():
            return self.recruit_rider()
        return None

    # ----- orders ----------------------------------------------------------
    def submit_order(self, res_pos, cus_pos):
        """Create an order, recruit if needed and dispatch pending orders.

        Args:
            res_pos (sequence[int]): Restaurant ``(x, y)``.
            cus_pos (sequence[int]): Customer ``(x, y)``.

        Returns:
            tuple[Order, Rider | None]: The order and the newly recruited rider
            (``None`` if no rider was added).
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        new_rider = self.maybe_recruit()
        self.dispatch_pending()
        return order, new_rider

    def dispatch_pending(self):
        """Assign pending orders FIFO until one cannot be assigned.

        Returns:
            list[Order]: Orders assigned during this call.
        """
        assigned = []
        for order in list(self.pending_orders):
            if self.order_manager.assign_order(order) is None:
                break
            assigned.append(order)
        return assigned

    # ----- simulation ------------------------------------------------------
    def tick(self):
        """Advance simulated time by one unit and move every rider.

        Returns:
            int: The new tick value.
        """
        now = self.current_tick + 1
        globalvar.set_value("tick", now)
        for rider in list(self.riders):
            rider.move()
        return now

    def check_consistency(self):
        """Verify and repair internal state after an unexpected error.

        Returns:
            list[str]: Human-readable descriptions of repaired issues.
        """
        issues = []
        seen_ids = set()
        rider_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id} found")
            seen_ids.add(rider.rider_id)
            rider_ids.add(rider.rider_id)
            if rider.state != STATE_IDLE and not rider.active_orders():
                rider.state = STATE_IDLE
                issues.append(f"rider {rider.rider_id} reset to idle "
                              f"(no active orders)")

        for order in globalvar.get_value("orders") or []:
            if order.status == ORDER_ASSIGNED and order.rider_id not in rider_ids:
                order.status = ORDER_PENDING
                order.rider_id = None
                if order not in self.pending_orders:
                    self.pending_orders.append(order)
                issues.append(f"order {order.id} returned to pending queue")

        if not isinstance(self.funds, int):
            self.funds = int(self.funds or 0)
            issues.append("funds coerced to integer")

        for issue in issues:
            logger.warning("Consistency repair: %s", issue)
        return issues
