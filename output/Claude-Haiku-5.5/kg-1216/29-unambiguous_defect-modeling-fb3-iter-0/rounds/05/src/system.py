"""System-level resource management: funds, recruitment, clock, persistence."""

import json
import logging

import globalvar
from config import get_setting
from order import OrderManager
from order_model import STATUS_REJECTED
from rider import IDLE, Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Coordinates funds, riders, orders and the simulation clock.

    Attributes:
        funds: Current system balance (may become negative).
        rider_id_counter: Last rider identifier issued.
        is_running: Main loop control flag.
        current_tick: Number of ticks elapsed.
        recruitment_cost: Funds deducted per recruited rider.
        max_riders: Upper bound on fleet size.
        min_riders: Fleet size maintained at startup.
        order_manager: The :class:`order.OrderManager` in use.
    """

    def __init__(self):
        """Initialise state from the configuration settings."""
        self.funds = int(get_setting("initial_funds"))
        self.rider_id_counter = 0
        self.is_running = True
        self.current_tick = 0
        self.recruitment_cost = int(get_setting("recruitment_cost"))
        self.max_riders = int(get_setting("max_riders"))
        self.min_riders = int(get_setting("min_riders"))
        globalvar.set_value("riders", [])
        globalvar.set_value("orders", [])
        globalvar.set_value("current_tick", 0)
        self.order_manager = OrderManager()

    @property
    def riders(self):
        """Return the live list of riders from the global store."""
        return globalvar.get_value("riders")

    def can_recruit(self):
        """Return True if funds cover a recruit and the fleet has room.

        Returns:
            Boolean recruitment eligibility.
        """
        return self.funds >= self.recruitment_cost and len(self.riders) < self.max_riders

    def recruit_rider(self):
        """Create a new rider, deducting the recruitment cost.

        Returns:
            The new :class:`rider.Rider`, or ``None`` if recruitment is not
            possible.
        """
        if not self.can_recruit():
            logger.info("Recruitment skipped (funds=%d, riders=%d)", self.funds, len(self.riders))
            return None
        self.funds -= self.recruitment_cost
        self.rider_id_counter += 1
        new_rider = Rider(self.rider_id_counter)
        self.riders.append(new_rider)
        logger.info("Recruited rider %d; funds now %d", new_rider.rider_id, self.funds)
        return new_rider

    def ensure_min_riders(self):
        """Recruit riders until the minimum fleet size is reached."""
        while len(self.riders) < self.min_riders:
            if self.recruit_rider() is None:
                break

    def accept_order(self, res_pos, cus_pos):
        """Create an order and dispatch it, recruiting a rider if required.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            Tuple ``(order, rider, new_rider_added)``. ``rider`` is ``None``
            when the order was rejected.
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        rider = self.order_manager.dispatch(order)
        new_rider_added = False
        if rider is None:
            recruited = self.recruit_rider()
            if recruited is not None:
                new_rider_added = True
                rider = self.order_manager.dispatch(order)
        if rider is None:
            order.status = STATUS_REJECTED
            logger.warning("Order %d rejected: no capacity and insufficient funds", order.id)
        return order, rider, new_rider_added

    def tick(self):
        """Advance the simulation by one tick and move every rider."""
        if not self.is_running:
            return
        self.current_tick += 1
        globalvar.set_value("current_tick", self.current_tick)
        for current_rider in list(self.riders):
            try:
                current_rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Error moving rider %d; recovering", current_rider.rider_id)
                current_rider.recover()

    def check_consistency(self):
        """Verify internal invariants and report any problems.

        Returns:
            List of human-readable issue descriptions (empty when healthy).
        """
        issues = []
        ids = [current_rider.rider_id for current_rider in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider identifiers detected")
        if len(self.riders) > self.max_riders:
            issues.append("fleet size exceeds configured maximum")
        for current_rider in self.riders:
            if not current_rider.orders and current_rider.state != IDLE:
                issues.append(f"rider {current_rider.rider_id} is busy without orders")
            for order in current_rider.orders:
                if order.rider_id != current_rider.rider_id:
                    issues.append(
                        f"order {order.id} is listed by rider {current_rider.rider_id} "
                        f"but assigned to {order.rider_id}"
                    )
        return issues

    def to_dict(self):
        """Serialise the full system state.

        Returns:
            JSON-compatible dictionary of funds, clock, riders and orders.
        """
        return {
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "current_tick": self.current_tick,
            "riders": [current_rider.to_dict() for current_rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }

    def save_state(self, path):
        """Write the system state to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("State saved to %s", path)


def init_system():
    """Initialise global state and create the system manager.

    Resets the global store, creates a :class:`SystemManager`, and recruits
    the minimum fleet size.

    Returns:
        The initialised :class:`SystemManager`.
    """
    globalvar._init()
    manager = SystemManager()
    manager.ensure_min_riders()
    return manager
