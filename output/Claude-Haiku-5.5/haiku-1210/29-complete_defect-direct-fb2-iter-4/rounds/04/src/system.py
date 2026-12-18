"""System initialization and core system management.

Responsible for funds, rider lifecycle (CRUD), automatic recruitment,
the simulation tick, consistency checks and state persistence.
"""

import json
import logging

import config
import globalvar
from rider import IDLE, Rider

LOGGER = logging.getLogger("dispatch.system")


def init_system():
    """Initialise global state and return a SystemManager.

    Sets the rider list to empty, rider ID counter to 0, running state to
    True, tick to 0 and funds to the configured starting capital.

    Returns:
        A SystemManager instance.
    """
    globalvar._init()
    globalvar.set_value("funds", config.get_param("start_funds"))
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    LOGGER.info("System initialised")
    return SystemManager()


class SystemManager:
    """Manage funds, riders and the simulation clock."""

    @property
    def funds(self):
        """Current system fund balance (integer, may be negative)."""
        return globalvar.get_value("funds") or 0

    def add_funds(self, amount):
        """Add (or subtract, with negative amount) funds.

        Args:
            amount: Integer amount to add.

        Returns:
            The new fund balance.
        """
        new_value = self.funds + int(amount)
        globalvar.set_value("funds", new_value)
        return new_value

    @property
    def riders(self):
        """The dynamic list of riders."""
        return globalvar.get_value("riders")

    @property
    def tick_count(self):
        """Current simulated tick."""
        return globalvar.get_value("tick") or 0

    @property
    def running(self):
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running"))

    def stop(self):
        """Request the main loop to stop."""
        globalvar.set_value("running", False)

    def create_rider(self):
        """Create a new idle rider with the next unique ID.

        Returns:
            The newly created Rider.
        """
        counter = (globalvar.get_value("rider_id_counter") or 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        LOGGER.info("Rider %s recruited", counter)
        return rider

    def find_rider(self, rider_id):
        """Return the rider with the given ID or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id):
        """Remove an idle rider with no orders.

        Args:
            rider_id: ID of the rider to remove.

        Returns:
            True if the rider was removed, False otherwise.
        """
        rider = self.find_rider(rider_id)
        if rider is None or rider.orders or rider.state != IDLE:
            return False
        self.riders.remove(rider)
        LOGGER.info("Rider %s removed", rider_id)
        return True

    def check_recruitment(self):
        """Recruit a rider automatically when funds reach the threshold.

        Returns:
            The new Rider if one was created, otherwise None.
        """
        if self.funds < config.get_param("recruit_threshold"):
            return None
        self.add_funds(-config.get_param("rider_hire_cost"))
        return self.create_rider()

    def tick(self):
        """Advance the simulation by one tick and move all riders.

        Returns:
            The new tick value.
        """
        globalvar.set_value("tick", self.tick_count + 1)
        for rider in list(self.riders):
            rider.move()
        return self.tick_count

    def check_consistency(self):
        """Verify internal state consistency.

        Returns:
            List of human-readable issue descriptions (empty if healthy).
        """
        issues = []
        seen = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            if rider.state != IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} busy without orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order {order.id} not bound to rider {rider.rider_id}"
                    )
        if not isinstance(self.funds, int):
            issues.append("funds is not an integer")
        return issues

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_id_counter": globalvar.get_value("rider_id_counter") or 0,
            "config": dict(config.PARAMS),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict()
                       for order in (globalvar.get_value("orders") or [])],
        }

    def save_state(self, path):
        """Persist the system state as JSON.

        Args:
            path: Destination file path.

        Returns:
            True on success, False on failure.
        """
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.to_dict(), handle, indent=2)
        except OSError as exc:
            LOGGER.error("Failed to save state to %s: %s", path, exc)
            return False
        LOGGER.info("State saved to %s", path)
        return True
