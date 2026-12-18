"""System state management: initialization, funds, rider roster and ticks."""

import logging

import config
import globalvar
from order_model import STATUS_COMPLETED
from rider import DELIVERING, IDLE, PICKING_UP, Rider

logger = logging.getLogger(__name__)


def init_system():
    """Initialize global state: funds, rider list, counters and clock.

    Resets the global store, so each call starts a fresh simulation.
    """
    globalvar._init()
    globalvar.set_value("funds", int(config.CONFIG["initial_funds"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    logger.info("System initialized with funds=%s", config.CONFIG["initial_funds"])


def get_funds():
    """Return the current system fund balance."""
    return globalvar.get_value("funds")


def add_funds(amount):
    """Add ``amount`` (may be negative) to the system funds.

    Args:
        amount: Integer amount to add.
    """
    globalvar.set_value("funds", get_funds() + int(amount))


def _riders():
    """Return the rider roster, creating an empty list when missing."""
    riders = globalvar.get_value("riders")
    if riders is None:
        riders = []
        globalvar.set_value("riders", riders)
    return riders


def recruit_rider():
    """Create a new rider when funds and capacity allow.

    Returns:
        Rider or None: The new rider, or None when the roster is full or the
        funds cannot cover the recruitment cost.
    """
    riders = _riders()
    if len(riders) >= int(config.CONFIG["max_riders"]):
        logger.warning("Recruitment refused: roster full (%d riders)", len(riders))
        return None
    cost = int(config.CONFIG["recruit_cost"])
    funds = get_funds() or 0
    if funds < cost:
        logger.warning("Recruitment refused: funds %s below cost %s", funds, cost)
        return None
    new_id = (globalvar.get_value("rider_id_counter") or 0) + 1
    rider = Rider(new_id)
    globalvar.set_value("rider_id_counter", new_id)
    globalvar.set_value("funds", funds - cost)
    riders.append(rider)
    logger.info("Recruited rider #%d for %d", new_id, cost)
    return rider


def remove_rider(rider_id):
    """Remove an idle rider with no orders from the roster.

    Args:
        rider_id: Identifier of the rider to remove.

    Returns:
        Rider: The removed rider.

    Raises:
        ValueError: If the rider does not exist or still has orders.
    """
    riders = _riders()
    for index, rider in enumerate(riders):
        if rider.rider_id == rider_id:
            if rider.orders:
                raise ValueError(f"rider #{rider_id} still has active orders")
            del riders[index]
            logger.info("Removed rider #%d", rider_id)
            return rider
    raise ValueError(f"rider #{rider_id} not found")


class SystemManager:
    """Owns the simulation clock, rider roster, funds and run flag."""

    def __init__(self):
        """Initialize the global system state."""
        init_system()

    @property
    def funds(self):
        """Current system fund balance."""
        return get_funds()

    @property
    def riders(self):
        """Rider roster list."""
        return _riders()

    @property
    def tick(self):
        """Current simulated time."""
        return globalvar.get_value("tick") or 0

    @property
    def running(self):
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("running"))

    def stop(self):
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)

    def advance(self, ticks=1):
        """Advance the simulation by ``ticks`` units of time.

        Each tick increments the clock and moves every rider once. A rider
        that raises an exception is reset to idle so the simulation continues.

        Args:
            ticks: Number of ticks to simulate (non-negative).

        Returns:
            int: The clock value after advancing.

        Raises:
            ValueError: If ``ticks`` is negative.
        """
        if ticks < 0:
            raise ValueError("tick count must be non-negative")
        for _ in range(ticks):
            globalvar.set_value("tick", self.tick + 1)
            for rider in list(self.riders):
                try:
                    rider.move()
                except Exception:  # pragma: no cover - defensive recovery
                    logger.exception("Rider #%s failed; resetting", rider.rider_id)
                    rider.reset_idle()
        return self.tick

    def check_consistency(self, repair=True):
        """Verify roster and order consistency, optionally repairing issues.

        Args:
            repair: When True, fix the issues found.

        Returns:
            list[str]: Human-readable descriptions of issues found.
        """
        issues = []
        seen = set()
        for rider in list(self.riders):
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            if rider.state not in (IDLE, PICKING_UP, DELIVERING):
                issues.append(f"rider #{rider.rider_id} has invalid state {rider.state}")
                if repair:
                    rider.reset_idle()
            if not rider.orders and rider.state != IDLE:
                issues.append(f"rider #{rider.rider_id} is busy without orders")
                if repair:
                    rider.reset_idle()
            for order in list(rider.orders):
                if order.rider_id != rider.rider_id:
                    issues.append(f"order #{order.id} is held by rider "
                                  f"#{rider.rider_id} but assigned to {order.rider_id}")
                    if repair:
                        order.rider_id = rider.rider_id
                if order.status == STATUS_COMPLETED:
                    issues.append(f"completed order #{order.id} still on rider "
                                  f"#{rider.rider_id}")
                    if repair:
                        rider.orders.remove(order)
        max_id = max(seen) if seen else 0
        counter = globalvar.get_value("rider_id_counter") or 0
        if counter < max_id:
            issues.append(f"rider id counter {counter} is behind {max_id}")
            if repair:
                globalvar.set_value("rider_id_counter", max_id)
        for issue in issues:
            logger.warning("Consistency issue: %s", issue)
        return issues
