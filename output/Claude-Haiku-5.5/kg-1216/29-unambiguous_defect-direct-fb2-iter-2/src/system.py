"""System initialisation, fund management, rider recruitment and ticking."""

import json
import logging

import config
import globalvar
from rider import Rider, STATE_IDLE

logger = logging.getLogger(__name__)


def init_system():
    """Initialise all global system parameters to their startup values.

    Sets funds to INITIAL_FUNDS, an empty rider list, rider ID counter to 0,
    running state to True, the tick counter to 0 and an empty order registry.
    """
    globalvar._init()
    globalvar.set_value("funds", config.INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("orders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    logger.info("System initialised with funds=%s", config.INITIAL_FUNDS)


class SystemManager:
    """Core manager for funds, riders, simulated time and persistence."""

    def get_funds(self):
        """Return the current system fund balance."""
        return globalvar.get_value("funds", 0)

    def add_funds(self, amount):
        """Add (or, if negative, deduct) funds and return the new balance."""
        balance = self.get_funds() + int(amount)
        globalvar.set_value("funds", balance)
        return balance

    def riders(self):
        """Return the live list of riders."""
        return globalvar.get_value("riders", [])

    def current_tick(self):
        """Return the current simulated tick."""
        return globalvar.get_value("tick", 0)

    def recruit_rider(self):
        """Recruit a new rider if funds allow and the fleet is not full.

        The recruitment cost is deducted from system funds.

        Returns:
            The new Rider, or None if recruitment was not possible.
        """
        riders = self.riders()
        if len(riders) >= config.MAX_RIDERS:
            logger.info("Recruitment skipped: fleet at capacity")
            return None
        if self.get_funds() < config.RECRUIT_COST:
            logger.warning("Recruitment skipped: insufficient funds")
            return None
        self.add_funds(-config.RECRUIT_COST)
        new_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", new_id)
        rider = Rider(new_id)
        riders.append(rider)
        logger.info("Recruited rider %s", new_id)
        return rider

    def advance_tick(self):
        """Advance the simulation by one tick and move every rider.

        Returns:
            List of log entries generated during this tick.
        """
        globalvar.set_value("tick", self.current_tick() + 1)
        events = []
        for rider in list(self.riders()):
            events.extend(rider.move())
        return events

    def is_running(self):
        """Return the main loop running flag."""
        return bool(globalvar.get_value("running", False))

    def stop(self):
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)

    def check_consistency(self):
        """Check internal state invariants.

        Returns:
            List of human-readable problem descriptions (empty if consistent).
        """
        issues = []
        if not isinstance(self.get_funds(), int):
            issues.append("system funds is not an integer")
        ids = set()
        for rider in self.riders():
            if rider.rider_id in ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            ids.add(rider.rider_id)
            if rider.state == STATE_IDLE and rider.orders:
                issues.append(f"rider {rider.rider_id} idle with active orders")
            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} busy without orders")
            if not (0 <= rider.x <= config.MAP_SIZE and
                    0 <= rider.y <= config.MAP_SIZE):
                issues.append(f"rider {rider.rider_id} outside map")
        for order in globalvar.get_value("orders", []):
            if order.is_active() and order.rider_id is not None:
                holder_ids = {r.rider_id for r in self.riders()}
                if order.rider_id not in holder_ids:
                    issues.append(
                        f"order {order.id} assigned to unknown rider "
                        f"{order.rider_id}")
        return issues

    def to_dict(self):
        """Return a JSON-serialisable snapshot of system state."""
        return {
            "tick": self.current_tick(),
            "funds": self.get_funds(),
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [rider.to_dict() for rider in self.riders()],
            "orders": [order.to_dict()
                       for order in globalvar.get_value("orders", [])],
            "config": {name: getattr(config, name)
                       for name in sorted(config.CONFIGURABLE_PARAMS)},
        }

    def save_snapshot(self, path):
        """Write the current system state to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("Snapshot written to %s", path)
