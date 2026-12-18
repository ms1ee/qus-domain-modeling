"""System-level management: initialisation, funds, recruitment, tick loop and persistence."""

import json
import logging

from config import CONFIG
from globalvar import _init, get_value, set_value
from rider import Rider, STATE_IDLE

logger = logging.getLogger(__name__)


def init_system():
    """Initialise the system's global variables to their start-up defaults.

    Sets funds to 1000, an empty rider list, rider ID counter 0, running
    state True and simulated time 0.
    """
    _init()
    logger.info("System initialised with funds=%s", get_value("funds"))


class SystemManager:
    """Manages funds, rider recruitment, the simulation tick and state persistence."""

    def funds(self):
        """Return the current system funds."""
        return get_value("funds")

    def idle_rider_count(self):
        """Return the number of riders in the idle state."""
        return sum(1 for rider in get_value("riders") if rider.state == STATE_IDLE)

    def find_rider(self, rider_id):
        """Return the rider with the given ID, or None."""
        for rider in get_value("riders"):
            if rider.rider_id == rider_id:
                return rider
        return None

    def maybe_recruit(self, pending_count):
        """Recruit a new rider if the recruitment rule is satisfied.

        Rule: funds >= recruit_min_funds AND pending orders > idle riders.
        A recruited rider costs ``recruit_cost`` from system funds.

        Args:
            pending_count: Number of orders currently waiting for a rider.

        Returns:
            The newly created Rider, or None if no rider was recruited.
        """
        if self.funds() < CONFIG["recruit_min_funds"]:
            return None
        if pending_count <= self.idle_rider_count():
            return None
        set_value("funds", self.funds() - CONFIG["recruit_cost"])
        counter = (get_value("rider_id_counter") or 0) + 1
        set_value("rider_id_counter", counter)
        rider = Rider(counter)
        get_value("riders").append(rider)
        logger.info("Recruited rider %d; funds now %d", counter, self.funds())
        return rider

    def tick(self, order_manager):
        """Advance the simulation by one tick.

        Steps: increment the clock, recruit riders if needed, assign pending
        orders, then move every rider.

        Args:
            order_manager: The OrderManager used for assignments.
        """
        set_value("time", (get_value("time") or 0) + 1)
        self.maybe_recruit(order_manager.pending_count())
        order_manager.assign_pending()
        for rider in get_value("riders"):
            rider.move()

    def repair_state(self, order_manager):
        """Check and repair internal consistency after an unexpected error.

        Removes completed or invalid orders from the pending queue, clears
        dangling current-order references, and resets riders with no work
        to the idle state.

        Args:
            order_manager: The OrderManager (kept for interface symmetry).
        """
        pending = get_value("pending_orders")
        pending[:] = [order for order in pending if order.status == "pending"]
        for rider in get_value("riders"):
            if rider.current_order is not None and rider.current_order.status == "completed":
                rider.current_order = None
            if not rider.active_orders() and rider.state != STATE_IDLE:
                logger.warning("Repairing rider %d: no active orders, resetting to idle.",
                               rider.rider_id)
                rider.state = STATE_IDLE
                rider.current_order = None
            if rider.state != STATE_IDLE and rider.current_order is None:
                rider.state = STATE_IDLE
        logger.info("System state consistency check completed.")

    def snapshot(self):
        """Return a JSON-serialisable snapshot of the whole system state.

        Returns:
            Dictionary containing configuration, funds, time, riders (with logs),
            order history and the pending order IDs.
        """
        return {
            "config": dict(CONFIG),
            "funds": self.funds(),
            "time": get_value("time"),
            "rider_id_counter": get_value("rider_id_counter"),
            "riders": [
                {
                    "rider_id": rider.rider_id,
                    "x": rider.x,
                    "y": rider.y,
                    "speed": rider.speed,
                    "state": rider.state,
                    "special_case": rider.special_case,
                    "order_ids": [order.id for order in rider.orders],
                    "log": rider.log,
                }
                for rider in get_value("riders")
            ],
            "orders": [order.to_dict() for order in get_value("orders")],
            "pending_order_ids": [order.id for order in get_value("pending_orders")],
        }

    def save_state(self, path):
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        logger.info("System state saved to %s", path)
