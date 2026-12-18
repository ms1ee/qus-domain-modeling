"""System resource management: funds, riders, simulated time and persistence."""

import json
import logging

import globalvar
from order_model import Order
from rider import Rider, STATE_IDLE

logger = logging.getLogger(__name__)

INITIAL_FUNDS = 1000
RECRUIT_MIN_FUNDS = 300
RECRUIT_COST = 500
STATE_FILE_VERSION = 1


def init_system() -> None:
    """Initialise all core global parameters for a fresh simulation.

    Sets funds to 1000, an empty rider list, rider ID counter to 0, the
    running flag to True, an empty order list, and simulated time to 0.
    """
    globalvar._init()
    globalvar.set_value("funds", INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("orders", [])
    globalvar.set_value("order_id_counter", 0)
    globalvar.set_value("sim_time", 0)
    logger.info("System initialised with funds=%s", INITIAL_FUNDS)


class SystemManager:
    """Facade over the global system state (funds, riders, time, running flag)."""

    # ------------------------------------------------------------------
    # Running state and simple accessors
    # ------------------------------------------------------------------
    def is_running(self) -> bool:
        """Return True while the main loop should keep running."""
        return bool(globalvar.get_value("running", False))

    def stop(self) -> None:
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)

    def get_funds(self) -> int:
        """Return the current system fund balance."""
        return int(globalvar.get_value("funds", 0))

    def _set_funds(self, value: int) -> None:
        """Store a new fund balance."""
        globalvar.set_value("funds", int(value))

    def riders(self) -> list:
        """Return the live list of riders."""
        return globalvar.get_value("riders", [])

    def orders(self) -> list:
        """Return the live list of all orders (history included)."""
        return globalvar.get_value("orders", [])

    def sim_time(self) -> int:
        """Return the simulated time in ticks."""
        return int(globalvar.get_value("sim_time", 0))

    def idle_rider_count(self) -> int:
        """Return the number of riders currently in the idle state."""
        return sum(1 for rider in self.riders() if rider.state == STATE_IDLE)

    def find_rider(self, rider_id):
        """Return the rider with ``rider_id``, or None if it does not exist."""
        for rider in self.riders():
            if rider.rider_id == rider_id:
                return rider
        return None

    # ------------------------------------------------------------------
    # Rider recruitment
    # ------------------------------------------------------------------
    def create_rider(self) -> Rider:
        """Create a new rider with an auto-incremented ID and add it to the list.

        Returns:
            The newly created ``Rider``.
        """
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders().append(rider)
        logger.info("Rider %s recruited", counter)
        return rider

    def should_recruit(self, pending_count: int) -> bool:
        """Return True if a rider should be recruited for ``pending_count`` orders.

        Recruitment requires funds of at least 300 and more pending orders
        than idle riders.
        """
        return self.get_funds() >= RECRUIT_MIN_FUNDS and pending_count > self.idle_rider_count()

    def try_recruit(self, pending_count: int) -> bool:
        """Recruit one rider if the recruitment condition holds.

        Deducts the recruitment cost (500) from system funds.

        Returns:
            True if a rider was recruited, otherwise False.
        """
        if not self.should_recruit(pending_count):
            return False
        self._set_funds(self.get_funds() - RECRUIT_COST)
        self.create_rider()
        return True

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def advance_time(self) -> None:
        """Advance the simulation by one tick and move every rider."""
        globalvar.set_value("sim_time", self.sim_time() + 1)
        for rider in list(self.riders()):
            rider.move()

    def check_consistency(self) -> list:
        """Verify internal invariants and return a list of problem descriptions.

        An empty list means the state is consistent.
        """
        issues = []
        funds = globalvar.get_value("funds")
        if not isinstance(funds, int):
            issues.append("system funds is not an integer")
        rider_ids = [rider.rider_id for rider in self.riders()]
        if len(set(rider_ids)) != len(rider_ids):
            issues.append("duplicate rider identifiers detected")
        for rider in self.riders():
            active = rider.active_orders()
            if rider.state == STATE_IDLE and active:
                issues.append(f"rider {rider.rider_id} is idle but has active orders")
            if rider.state != STATE_IDLE and not active:
                issues.append(f"rider {rider.rider_id} is busy but has no active orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(f"order {order.id} is listed under rider {rider.rider_id} but assigned elsewhere")
        for order in self.orders():
            if order.status != "pending" and order.rider_id not in rider_ids:
                issues.append(f"order {order.id} references missing rider {order.rider_id}")
        return issues


# ----------------------------------------------------------------------
# Persistence (JSON)
# ----------------------------------------------------------------------
def save_state(path: str) -> None:
    """Write system parameters, riders and order history to a JSON file.

    Args:
        path: Destination file path.
    """
    manager = SystemManager()
    data = {
        "version": STATE_FILE_VERSION,
        "parameters": {
            "initial_funds": INITIAL_FUNDS,
            "recruit_min_funds": RECRUIT_MIN_FUNDS,
            "recruit_cost": RECRUIT_COST,
        },
        "funds": manager.get_funds(),
        "sim_time": manager.sim_time(),
        "rider_id_counter": int(globalvar.get_value("rider_id_counter", 0)),
        "order_id_counter": int(globalvar.get_value("order_id_counter", 0)),
        "riders": [rider.to_dict() for rider in manager.riders()],
        "orders": [order.to_dict() for order in manager.orders()],
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    logger.info("State saved to %s", path)


def load_state(path: str) -> None:
    """Restore the simulation state from a JSON file written by :func:`save_state`.

    Args:
        path: Source file path.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON content is malformed.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    orders = [Order.from_dict(item) for item in data.get("orders", [])]
    orders_by_id = {order.id: order for order in orders}
    riders = [Rider.from_dict(item, orders_by_id) for item in data.get("riders", [])]

    init_system()
    globalvar.set_value("funds", int(data.get("funds", INITIAL_FUNDS)))
    globalvar.set_value("sim_time", int(data.get("sim_time", 0)))
    globalvar.set_value("rider_id_counter", int(data.get("rider_id_counter", 0)))
    globalvar.set_value("order_id_counter", int(data.get("order_id_counter", 0)))
    globalvar.set_value("orders", orders)
    globalvar.set_value("riders", riders)
    logger.info("State loaded from %s", path)
