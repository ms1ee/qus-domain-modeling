"""System initialization, funds management, rider recruitment and tick loop."""

import json
import logging

import globalvar
from rider import Rider, STATE_IDLE

logger = logging.getLogger(__name__)

INITIAL_FUNDS = 1000
RECRUIT_FUND_THRESHOLD = 300
RECRUIT_COST = 500
GRID_SIZE = 8
CELL_SIZE = 100
MAP_SIZE = 800


def build_grid():
    """Build the 8x8 grid of cells, each identified by its top-left corner.

    Returns:
        Nested list ``grid[row][col]`` of ``(x, y)`` tuples.
    """
    return [[(col * CELL_SIZE, row * CELL_SIZE) for col in range(GRID_SIZE)]
            for row in range(GRID_SIZE)]


def init_system():
    """Reset global state and initialise the core system parameters.

    Sets funds to 1000, an empty rider list, the rider ID counter to 0,
    the running flag to True, the simulation tick to 0 and builds the grid.
    """
    globalvar._init()
    globalvar.set_value("funds", INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("orders", [])
    globalvar.set_value("tick", 0)
    globalvar.set_value("grid", build_grid())
    logger.info("System initialised with funds=%s", INITIAL_FUNDS)


class SystemManager:
    """Manages funds, riders, recruitment and the simulation clock."""

    @property
    def funds(self):
        """Return the current system fund balance."""
        return globalvar.get_value("funds", 0)

    def adjust_funds(self, delta):
        """Add ``delta`` (may be negative) to the system funds.

        Args:
            delta: Amount to add; negative values deduct funds.
        """
        globalvar.set_value("funds", self.funds + int(delta))

    @property
    def tick(self):
        """Return the current simulation tick."""
        return globalvar.get_value("tick", 0)

    def riders(self):
        """Return the list of riders."""
        return globalvar.get_value("riders", [])

    def next_rider_id(self):
        """Increment the rider ID counter and return the new unique ID."""
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        return counter

    def idle_rider_count(self):
        """Return the number of riders that are idle and have no active orders."""
        return sum(1 for r in self.riders()
                   if r.state == STATE_IDLE and not r.active_orders())

    def pending_order_count(self):
        """Return the number of orders not yet assigned to any rider."""
        orders = globalvar.get_value("orders", [])
        return sum(1 for o in orders
                   if o.rider_id is None and o.status != "completed")

    def create_rider(self):
        """Create a new rider at (400, 400), charge the recruitment cost.

        Returns:
            The newly created Rider.
        """
        rider = Rider(self.next_rider_id())
        self.riders().append(rider)
        self.adjust_funds(-RECRUIT_COST)
        logger.info("Recruited rider %s; funds now %s", rider.rider_id, self.funds)
        return rider

    def maybe_recruit(self):
        """Recruit a rider when funds allow and demand exceeds idle capacity.

        Trigger: funds >= 300 and pending orders > idle riders.

        Returns:
            The new Rider, or None when no recruitment happened.
        """
        if self.funds >= RECRUIT_FUND_THRESHOLD and \
                self.pending_order_count() > self.idle_rider_count():
            return self.create_rider()
        return None

    def dispatch_pending(self, order_manager):
        """Try to assign every pending order, recruiting riders when needed.

        Args:
            order_manager: The OrderManager holding the orders.

        Returns:
            List of ``(order_id, rider_id)`` tuples for successful assignments.
        """
        assignments = []
        for order in order_manager.pending_orders():
            self.maybe_recruit()
            rider = order_manager.assign_order(order)
            if rider is not None:
                assignments.append((order.id, rider.rider_id))
        return assignments

    def check_consistency(self):
        """Verify and repair basic state invariants.

        Returns:
            List of human-readable issue descriptions that were found.
        """
        issues = []
        seen_ids = set()
        for rider in self.riders():
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if rider.state not in (0, 1, 2):
                issues.append(f"rider {rider.rider_id} has invalid state {rider.state}")
                rider.state = STATE_IDLE
            if not rider.active_orders() and rider.state != STATE_IDLE:
                issues.append(f"rider {rider.rider_id} had no orders but was not idle")
                rider.state = STATE_IDLE
            rider.x = max(0, min(MAP_SIZE, rider.x))
            rider.y = max(0, min(MAP_SIZE, rider.y))
        for issue in issues:
            logger.warning("Consistency issue repaired: %s", issue)
        return issues

    def advance_tick(self, order_manager=None):
        """Advance the simulation by one tick.

        Order of operations: increment the clock, dispatch pending orders,
        move every rider, then run consistency checks.

        Args:
            order_manager: Optional OrderManager used to dispatch pending orders.

        Returns:
            The new tick value.
        """
        globalvar.set_value("tick", self.tick + 1)
        if order_manager is not None:
            self.dispatch_pending(order_manager)
        for rider in self.riders():
            rider.move()
        self.check_consistency()
        return self.tick

    def save_state(self, path):
        """Persist system parameters, riders and orders to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "parameters": {
                "initial_funds": INITIAL_FUNDS,
                "recruit_fund_threshold": RECRUIT_FUND_THRESHOLD,
                "recruit_cost": RECRUIT_COST,
                "map_size": MAP_SIZE,
                "cell_size": CELL_SIZE,
                "grid_size": GRID_SIZE,
            },
            "funds": self.funds,
            "tick": self.tick,
            "riders": [r.to_dict() for r in self.riders()],
            "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)
