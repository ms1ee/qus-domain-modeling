"""System initialisation, funds management and rider recruitment."""

import json
import logging
import os

import config
import globalvar
from rider import Rider

LOGGER = logging.getLogger("dispatch.system")


def init_system():
    """Initialise global state and return a ``SystemManager``.

    Sets the rider list to empty, the rider ID counter to 0, the running flag
    to True, the starting funds from configuration, and the tick to 0.

    Returns:
        A ready-to-use ``SystemManager`` instance.
    """
    globalvar._init()
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("system_running", True)
    globalvar.set_value("funds", config.get_param("starting_funds"))
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    LOGGER.info("System initialised")
    return SystemManager()


class SystemManager:
    """Manages funds, the rider roster and the global simulation clock."""

    def __init__(self):
        """Bind to the global store.

        Raises:
            RuntimeError: If ``init_system`` has not been called.
        """
        if globalvar.get_value("riders") is None:
            raise RuntimeError("init_system() must be called before SystemManager")

    @property
    def riders(self):
        """Return the list of active riders."""
        return globalvar.get_value("riders", [])

    @property
    def funds(self):
        """Return the current system fund balance."""
        return globalvar.get_value("funds", 0)

    @funds.setter
    def funds(self, value):
        """Set the system fund balance to an integer value."""
        globalvar.set_value("funds", int(value))

    @property
    def tick(self):
        """Return the current simulated tick."""
        return globalvar.get_value("tick", 0)

    @property
    def running(self):
        """Return True while the main loop should keep running."""
        return bool(globalvar.get_value("system_running", False))

    def stop(self):
        """Request the main loop to stop."""
        globalvar.set_value("system_running", False)

    def find_rider(self, rider_id):
        """Return the rider with the given ID, or None.

        Args:
            rider_id: Rider identifier.

        Returns:
            The matching ``Rider`` or None.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def create_rider(self):
        """Create a new rider with an auto-incremented ID.

        Returns:
            The newly created ``Rider`` (status idle).
        """
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        LOGGER.info("Rider #%s recruited", counter)
        return rider

    def check_recruitment(self):
        """Recruit riders while funds are at or above the threshold.

        Each recruitment consumes ``rider_cost`` from the fund balance.

        Returns:
            List of riders created by this call (possibly empty).
        """
        threshold = config.get_param("recruit_threshold")
        cost = config.get_param("rider_cost")
        created = []
        while self.funds >= threshold:
            self.funds = self.funds - cost
            created.append(self.create_rider())
        return created

    def tick(self):
        """Advance simulated time by one unit.

        Order: increment the clock, run recruitment, then move every rider.

        Returns:
            List of riders recruited during this tick.
        """
        globalvar.set_value("tick", self.tick + 1)
        new_riders = self.check_recruitment()
        for rider in list(self.riders):
            rider.move()
        return new_riders

    def check_consistency(self, repair=True):
        """Verify system-wide invariants and optionally repair them.

        Args:
            repair: When True, fix detected problems.

        Returns:
            List of issue descriptions (empty when the system is consistent).
        """
        issues = []
        if not isinstance(globalvar.get_value("funds"), int):
            issues.append("system funds is not an integer")
            if repair:
                globalvar.set_value("funds", 0)

        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id #{rider.rider_id}")
            seen_ids.add(rider.rider_id)
            issues.extend(rider.check_consistency(repair=repair))

        for issue in issues:
            LOGGER.warning("Consistency issue: %s", issue)
        return issues

    def save_state(self, path):
        """Persist parameters, funds, riders and orders to a JSON file.

        The file is written to a temporary path and then moved into place so
        that a crash cannot leave a half-written file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "parameters": dict(config.PARAMS),
            "state": {
                "tick": self.tick,
                "funds": self.funds,
                "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
                "system_running": self.running,
            },
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [
                order.to_dict() for order in globalvar.get_value("orders", [])
            ],
        }
        temp_path = path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(temp_path, path)
        LOGGER.info("State saved to %s", path)
