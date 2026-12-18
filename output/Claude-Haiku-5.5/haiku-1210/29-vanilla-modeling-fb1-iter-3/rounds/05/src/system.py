"""System initialization, rider recruitment and simulation scheduling."""

import json
import logging

import config
import globalvar
from order import find_best_rider_for_order
from grid_map import GridMap
from rider import Rider, STATE_DELIVERING, STATE_IDLE, STATE_PICKING_UP

logger = logging.getLogger(__name__)


class SystemManager:
    """Core coordinator for funds, riders, orders and simulated time.

    All state lives in the global variable store (see ``globalvar``).
    """

    def __init__(self):
        """Create a system manager bound to the global store."""
        self.grid_map = GridMap()

    @property
    def funds(self):
        """int: Current system funds (may be negative)."""
        return globalvar.get_value("funds")

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def running_state(self):
        """bool: Whether the main loop should keep running."""
        return globalvar.get_value("running_state")

    @running_state.setter
    def running_state(self, value):
        globalvar.set_value("running_state", bool(value))

    @property
    def rider_id_counter(self):
        """int: Last issued rider identifier."""
        return globalvar.get_value("rider_id_counter")

    @rider_id_counter.setter
    def rider_id_counter(self, value):
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def simulated_time(self):
        """int: Current simulated tick."""
        return globalvar.get_value("simulated_time")

    @simulated_time.setter
    def simulated_time(self, value):
        globalvar.set_value("simulated_time", int(value))

    @property
    def riders(self):
        """list[Rider]: All riders currently in the system."""
        return globalvar.get_value("riders")

    @property
    def pending_orders(self):
        """list[Order]: Orders waiting for a rider."""
        return globalvar.get_value("pending_orders")

    @property
    def orders(self):
        """list[Order]: Every order created in this session."""
        return globalvar.get_value("orders")

    def find_rider(self, rider_id):
        """Look up a rider by identifier.

        Args:
            rider_id (int): Rider identifier.

        Returns:
            Rider | None: Matching rider or None.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_riders(self):
        """Return riders that are idle and have no orders.

        Returns:
            list[Rider]: Available riders.
        """
        return [rider for rider in self.riders if rider.is_idle()]

    def create_rider(self):
        """Recruit a new rider, deducting the recruitment cost.

        Returns:
            Rider: The newly created rider.
        """
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.funds = self.funds - config.RIDER_COST
        self.riders.append(rider)
        logger.info("Recruited rider %s", rider.rider_id)
        return rider

    def maybe_recruit_rider(self):
        """Recruit a rider when funds allow and demand exceeds idle riders.

        Returns:
            Rider | None: The new rider, or None if no recruitment happened.
        """
        if self.funds < config.RIDER_COST:
            return None
        if len(self.pending_orders) <= len(self.idle_riders()):
            return None
        return self.create_rider()

    def dispatch_pending_orders(self):
        """Assign each pending order to its closest eligible rider.

        Returns:
            list[tuple[Order, Rider]]: Pairs of assigned orders and riders.
        """
        assigned = []
        for order in list(self.pending_orders):
            rider = find_best_rider_for_order(order)
            if rider is None:
                continue
            order.assign_to(rider.rider_id)
            rider.orders.append(order)
            self.pending_orders.remove(order)
            assigned.append((order, rider))
            logger.info("Assigned order %s to rider %s", order.id, rider.rider_id)
        return assigned

    def schedule(self):
        """Run recruitment followed by order dispatch.

        Returns:
            tuple[Rider | None, list[tuple[Order, Rider]]]: Newly recruited
            rider (or None) and the list of assignments made.
        """
        recruited = self.maybe_recruit_rider()
        assigned = self.dispatch_pending_orders()
        return recruited, assigned

    def run_tick(self):
        """Advance the simulation by one tick.

        Increments simulated time, moves every rider, then schedules pending
        orders.
        """
        self.simulated_time = self.simulated_time + 1
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # Error recovery: keep the simulation running.
                logger.exception("Rider %s failed during move", rider.rider_id)
                rider.state = STATE_IDLE
                rider.path = []
        self.schedule()

    def check_consistency(self):
        """Verify internal invariants and report problems.

        Returns:
            list[str]: Human-readable descriptions of inconsistencies; empty
            when the state is consistent.
        """
        problems = []
        ids = [rider.rider_id for rider in self.riders]
        if len(ids) != len(set(ids)):
            problems.append("duplicate rider identifiers detected")
        for rider in self.riders:
            if rider.state in (STATE_PICKING_UP, STATE_DELIVERING) and not rider.orders:
                problems.append(f"rider {rider.rider_id} is active without orders")
            if len(rider.orders) > config.MAX_ORDERS_PER_RIDER:
                problems.append(f"rider {rider.rider_id} exceeds order capacity")
        for order in self.pending_orders:
            if order.status != "pending":
                problems.append(f"pending order {order.id} has status {order.status}")
        return problems

    def save_state(self, path):
        """Write parameters, riders and order history to a JSON file.

        Args:
            path (str): Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "parameters": config.snapshot(),
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "simulated_time": self.simulated_time,
            "riders": [rider.to_dict() for rider in self.riders],
            "pending_order_ids": [order.id for order in self.pending_orders],
            "orders": [order.to_dict() for order in self.orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)


def init_system():
    """Initialize global variables and return a system manager.

    Returns:
        SystemManager: Manager bound to freshly initialized global state.
    """
    globalvar._init()
    globalvar.set_value("running_state", True)
    system = SystemManager()
    logger.info("System initialized with funds %s", system.funds)
    return system
