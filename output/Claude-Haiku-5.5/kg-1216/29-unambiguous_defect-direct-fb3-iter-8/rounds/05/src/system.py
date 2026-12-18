"""System resource management: funds, rider recruitment, clock and persistence."""

import json
import logging
import os

import config
import globalvar
from rider import Rider

logger = logging.getLogger(__name__)


def init_system():
    """Reset the global store and initialise all core simulation parameters.

    Sets system funds, an empty rider list, the rider ID counter, the running
    flag, the simulation clock, and the order list.
    """
    globalvar._init()
    globalvar.set_value("funds", config.INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("order_counter", 0)
    logger.info("System initialised with funds=%s", config.INITIAL_FUNDS)


class SystemManager:
    """Facade over the global store for funds, riders and the simulation clock.

    The class holds no state of its own; every operation reads and writes the
    values managed by :mod:`globalvar`.
    """

    # ------------------------------------------------------------------
    # Funds
    # ------------------------------------------------------------------
    @property
    def funds(self):
        """Current system fund balance (may be negative)."""
        return globalvar.get_value("funds", 0)

    def can_afford(self, amount):
        """Return True if the system funds cover ``amount``."""
        return self.funds >= amount

    def spend(self, amount):
        """Deduct ``amount`` from funds.

        Returns:
            True if the funds were deducted, False if the amount is unaffordable.
        """
        if amount < 0:
            raise ValueError("amount must be non-negative")
        if not self.can_afford(amount):
            return False
        globalvar.set_value("funds", self.funds - amount)
        return True

    # ------------------------------------------------------------------
    # Riders
    # ------------------------------------------------------------------
    @property
    def riders(self):
        """The live list of riders (dynamic array)."""
        return globalvar.get_value("riders")

    def get_rider(self, rider_id):
        """Return the rider with ``rider_id``, or None if it does not exist."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def recruit_rider(self):
        """Create a new rider if capacity and funds allow.

        Returns:
            The newly created Rider, or None when the fleet is full or the
            funds cannot cover ``RIDER_COST``.
        """
        if len(self.riders) >= config.MAX_RIDERS:
            logger.warning("Recruitment refused: fleet is at capacity (%s).",
                           config.MAX_RIDERS)
            return None
        if not self.spend(config.RIDER_COST):
            logger.warning("Recruitment refused: insufficient funds (%s).", self.funds)
            return None
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        logger.info("Recruited rider #%s at (%s, %s); funds now %s",
                    rider.rider_id, rider.x, rider.y, self.funds)
        return rider

    # ------------------------------------------------------------------
    # Clock and running state
    # ------------------------------------------------------------------
    @property
    def current_tick(self):
        """The current simulation tick."""
        return globalvar.get_value("tick", 0)

    def advance(self, steps=1):
        """Run the simulation for ``steps`` ticks.

        Each tick increments the clock and calls ``move()`` on every rider. A
        failure in one rider is logged and recovered so the others continue.

        Returns:
            The simulation tick after advancing.
        """
        if steps < 1:
            raise ValueError("steps must be at least 1")
        for _ in range(steps):
            globalvar.set_value("tick", self.current_tick + 1)
            for rider in list(self.riders):
                try:
                    rider.move()
                except Exception:  # error recovery: keep the fleet running
                    logger.exception("Rider %s failed during tick; recovering.",
                                     rider.rider_id)
                    rider.state = Rider.IDLE
                    rider.special_case = False
        return self.current_tick

    @property
    def is_running(self):
        """True while the main loop should keep executing."""
        return bool(globalvar.get_value("running", False))

    def stop(self):
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)

    # ------------------------------------------------------------------
    # Consistency and persistence
    # ------------------------------------------------------------------
    def check_consistency(self):
        """Verify cross-object invariants.

        Returns:
            List of human-readable issue descriptions; empty when consistent.
        """
        issues = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if rider.rider_id > globalvar.get_value("rider_id_counter", 0):
                issues.append(f"rider id {rider.rider_id} exceeds counter")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order {order.id} listed by rider {rider.rider_id} "
                        f"but assigned to {order.rider_id}")
                if order.status == order.COMPLETED:
                    issues.append(f"completed order {order.id} still queued")
            if rider.state != Rider.IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} busy without orders")
        return issues

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "funds": self.funds,
            "tick": self.current_tick,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [rider.to_dict(include_log=True) for rider in self.riders],
            "orders": [order.to_dict() for order in globalvar.get_value("orders", [])],
        }

    def save_state(self, path):
        """Write the system snapshot to ``path`` as JSON.

        The file is written to a temporary name first and then moved into
        place, so an interrupted save never leaves a truncated file.
        """
        temp_path = path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        os.replace(temp_path, path)
        logger.info("System state saved to %s", path)
