"""System-level state management: funds, rider recruitment and simulation ticks."""

import json
import logging

import globalvar
from order import OrderManager
from rider import Rider, STATE_IDLE

logger = logging.getLogger(__name__)

INITIAL_FUNDS = 1000
RECRUIT_COST = 300
RECRUIT_MIN_FUNDS = 300


def init_system():
    """Initialize global state and return a SystemManager.

    Sets funds to 1000, an empty rider list, rider ID counter to 0, the
    running flag to True, tick to 0 and an empty order registry.

    Returns:
        A SystemManager instance bound to the initialized globals.
    """
    globalvar._init()
    globalvar.set_value("funds", INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    logger.info("System initialized with funds=%s", INITIAL_FUNDS)
    return SystemManager()


class SystemManager:
    """Coordinates funds, riders, orders and the simulation clock."""

    def __init__(self):
        """Create the manager with its order manager."""
        self.order_manager = OrderManager()

    @property
    def funds(self):
        """Current system funds."""
        return globalvar.get_value("funds")

    @property
    def riders(self):
        """List of all riders."""
        return globalvar.get_value("riders")

    @property
    def tick_count(self):
        """Current simulated tick."""
        return globalvar.get_value("tick")

    def idle_riders(self):
        """Return riders with idle state and no queued orders."""
        return [r for r in self.riders if r.state == STATE_IDLE and not r.orders]

    def recruit_rider(self):
        """Recruit a new rider if funds allow.

        Returns:
            The new Rider, or None if funds are below the recruitment threshold.
        """
        if self.funds < RECRUIT_MIN_FUNDS:
            logger.warning("Insufficient funds (%s) to recruit a rider", self.funds)
            return None
        rider_id = globalvar.get_value("rider_id_counter") + 1
        globalvar.set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id)  # registers itself in the global rider list
        globalvar.set_value("funds", self.funds - RECRUIT_COST)
        logger.info("Recruited rider %s; funds now %s", rider_id, self.funds)
        return rider

    def maybe_recruit(self):
        """Recruit a rider when pending orders exceed idle riders.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        if len(OrderManager.pending_orders()) > len(self.idle_riders()):
            return self.recruit_rider()
        return None

    def submit_order(self, res_pos, cus_pos):
        """Create an order, recruit if needed and assign it.

        Args:
            res_pos: Restaurant (x, y).
            cus_pos: Customer (x, y).

        Returns:
            Dict with keys "order", "rider" (or None) and "new_rider" (bool).
        """
        order = self.order_manager.create_order(res_pos, cus_pos, self.tick_count)
        new_rider = self.maybe_recruit()
        rider = self.order_manager.assign(order)
        return {"order": order, "rider": rider, "new_rider": new_rider is not None}

    def _retry_pending(self):
        """Attempt to assign any pending orders (error recovery)."""
        for order in OrderManager.pending_orders():
            self.maybe_recruit()
            self.order_manager.assign(order)

    def tick(self):
        """Advance the simulation by one tick.

        Increments the clock, moves every rider and retries assignment for
        pending orders.
        """
        globalvar.set_value("tick", self.tick_count + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Rider %s failed during tick; resetting", rider.rider_id)
                rider.state = STATE_IDLE
        self._retry_pending()

    def shutdown(self):
        """Stop the main loop."""
        globalvar.set_value("running", False)

    def save_state(self, path):
        """Persist system parameters, riders and order history as JSON.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "config": {
                "initial_funds": INITIAL_FUNDS,
                "recruit_cost": RECRUIT_COST,
                "recruit_min_funds": RECRUIT_MIN_FUNDS,
            },
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_id_counter": globalvar.get_value("rider_id_counter"),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in OrderManager.all_orders()],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)
