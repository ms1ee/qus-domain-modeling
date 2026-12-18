"""System management: funds, rider pool, simulated clock and persistence."""

import json
import logging
from typing import List, Optional

import globalvar
from order import OrderManager
from order_model import Order
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)

INITIAL_FUNDS = 1000
RECRUIT_MIN_FUNDS = 300
RECRUIT_COST = 300
STATE_FORMAT_VERSION = 1


def init_system() -> None:
    """Initialize all global parameters to their startup values.

    Sets funds to 1000, an empty rider list, rider ID counter to 0, the
    running flag to True, the clock to 0 and an empty order history.
    """
    globalvar._init()
    globalvar.set_value("system_funds", INITIAL_FUNDS)
    logger.info("system initialized with funds %s", INITIAL_FUNDS)


class SystemManager:
    """Coordinates riders, orders, funds and the tick loop."""

    def __init__(self) -> None:
        """Create the manager around the current global state."""
        self.orders = OrderManager()

    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return globalvar.get_value("system_funds", 0)

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("system_funds", value)

    @property
    def riders(self) -> List[Rider]:
        """The dynamic rider list."""
        return globalvar.get_value("riders", [])

    @property
    def clock(self) -> int:
        """Current simulated tick."""
        return globalvar.get_value("clock", 0)

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return globalvar.get_value("system_running", True)

    def stop(self) -> None:
        """Request the main loop to terminate."""
        globalvar.set_value("system_running", False)

    def find_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_rider_count(self) -> int:
        """Number of riders that are idle and have no orders."""
        return sum(1 for r in self.riders if r.is_idle)

    def pending_count(self) -> int:
        """Number of orders waiting for a rider."""
        return len(self.orders.pending_orders())

    def create_rider(self) -> Rider:
        """Recruit a new rider, deducting the recruitment cost.

        Returns:
            The newly created Rider.
        """
        rider_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id)
        self.riders.append(rider)
        self.funds = self.funds - RECRUIT_COST
        logger.info("rider %s recruited (funds now %s)", rider_id, self.funds)
        return rider

    def recruit_if_needed(self) -> int:
        """Recruit riders while funds allow and pending orders exceed idle riders.

        Returns:
            Number of riders recruited.
        """
        added = 0
        while (self.funds >= RECRUIT_MIN_FUNDS
               and self.pending_count() > self.idle_rider_count()):
            self.create_rider()
            added += 1
        return added

    def process_pending(self) -> int:
        """Assign pending orders, recruit if needed, then assign again.

        Returns:
            Number of riders recruited during this call.
        """
        self.orders.assign_pending_orders()
        added = self.recruit_if_needed()
        if added:
            self.orders.assign_pending_orders()
        return added

    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Increments the clock, moves every rider and then dispatches pending
        orders. An exception in one rider is logged and repaired so that
        the rest of the simulation keeps running.
        """
        globalvar.set_value("clock", self.clock + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recovery path
                logger.exception("rider %s failed during tick", rider.rider_id)
                self.repair()
        self.process_pending()

    def run_ticks(self, count: int) -> None:
        """Run ``count`` ticks in sequence."""
        for _ in range(count):
            self.tick()

    def check_consistency(self) -> List[str]:
        """Check internal invariants and return human-readable problems.

        Returns:
            List of issue descriptions; empty when the state is consistent.
        """
        issues: List[str] = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} is busy with no orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order {order.id} is in rider {rider.rider_id}'s list "
                        f"but assigned to {order.rider_id}")
                if order.is_completed:
                    issues.append(
                        f"completed order {order.id} still in rider "
                        f"{rider.rider_id}'s list")
        for order in self.orders.active_orders():
            if order.rider_id is not None and order.rider_id not in seen_ids:
                issues.append(
                    f"order {order.id} assigned to missing rider {order.rider_id}")
        return issues

    def repair(self) -> int:
        """Fix simple state mismatches (busy riders without orders).

        Returns:
            Number of riders whose state was corrected.
        """
        fixed = 0
        for rider in self.riders:
            if rider.state != STATE_IDLE and not rider.orders:
                rider.state = STATE_IDLE
                rider.special_case = False
                fixed += 1
        if fixed:
            logger.warning("repaired %s rider state(s)", fixed)
        return fixed

    def save_state(self, path: str) -> None:
        """Persist parameters, riders and orders to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "format_version": STATE_FORMAT_VERSION,
            "system": {
                "system_funds": self.funds,
                "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
                "order_counter": globalvar.get_value("order_counter", 0),
                "clock": self.clock,
                "system_running": self.running,
            },
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.orders.all_orders()],
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        logger.info("state saved to %s", path)


def load_state(path: str) -> SystemManager:
    """Restore the simulation from a JSON file written by ``save_state``.

    Args:
        path: Source file path.

    Returns:
        A SystemManager bound to the restored global state.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is invalid or malformed.
    """
    with open(path, "r", encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in {path}: {exc}") from exc
    try:
        sys_data = data["system"]
        init_system()
        orders = [Order.from_dict(d) for d in data.get("orders", [])]
        by_id = {o.id: o for o in orders}
        riders = [Rider.from_dict(d, by_id) for d in data.get("riders", [])]
        globalvar.set_value("orders", orders)
        globalvar.set_value("riders", riders)
        globalvar.set_value("system_funds", sys_data["system_funds"])
        globalvar.set_value("rider_id_counter", sys_data["rider_id_counter"])
        globalvar.set_value("order_counter", sys_data["order_counter"])
        globalvar.set_value("clock", sys_data["clock"])
        globalvar.set_value("system_running", sys_data.get("system_running", True))
    except (KeyError, TypeError) as exc:
        raise ValueError(f"malformed state file {path}: {exc}") from exc
    logger.info("state loaded from %s", path)
    return SystemManager()
