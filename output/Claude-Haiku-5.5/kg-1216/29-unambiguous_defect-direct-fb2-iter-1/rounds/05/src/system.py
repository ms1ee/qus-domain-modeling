"""System resource management: funds, riders, simulated time and persistence."""

import json
import logging

import config
import globalvar
from rider import Rider

logger = logging.getLogger(__name__)


def init_system():
    """Initialise all global variables to their startup values.

    Sets funds to the configured initial amount, creates an empty rider list,
    resets the rider and order ID counters, sets the running flag to True and
    the simulated time to zero.
    """
    globalvar._init()
    globalvar.set_value("funds", config.INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("time", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("order_id_counter", 0)
    logger.info("System initialised with funds=%d", config.INITIAL_FUNDS)


class SystemManager:
    """Coordinates funds, riders and the simulation clock."""

    @property
    def funds(self):
        """Return the current system funds."""
        return globalvar.get_value("funds", 0)

    def add_funds(self, amount):
        """Add (or subtract, if negative) an amount from system funds.

        Args:
            amount (int): Signed amount to apply.
        """
        globalvar.set_value("funds", self.funds + int(amount))

    @property
    def riders(self):
        """Return the list of riders."""
        return globalvar.get_value("riders", [])

    @property
    def time(self):
        """Return the current simulated tick."""
        return globalvar.get_value("time", 0)

    @property
    def running(self):
        """Return True while the main loop should continue."""
        return bool(globalvar.get_value("running", False))

    def stop(self):
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)

    def idle_riders(self):
        """Return riders that are idle and hold no orders."""
        return [r for r in self.riders if r.state == 0 and not r.orders]

    def can_recruit(self):
        """Return True if the rider cap allows and funds cover the recruit cost."""
        return (len(self.riders) < config.MAX_RIDERS
                and self.funds >= config.RIDER_RECRUIT_COST)

    def recruit_rider(self):
        """Create a new rider if permitted, charging the recruitment cost.

        Returns:
            Rider | None: The new rider, or None if recruitment is not allowed.
        """
        if not self.can_recruit():
            return None
        new_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", new_id)
        new_rider = Rider(new_id)
        self.riders.append(new_rider)
        self.add_funds(-config.RIDER_RECRUIT_COST)
        logger.info("Recruited rider %d; funds now %d", new_id, self.funds)
        return new_rider

    def ensure_capacity(self):
        """Recruit a rider when no rider is free and funds allow.

        Returns:
            Rider | None: The newly recruited rider, or None if none was added.
        """
        if self.idle_riders():
            return None
        return self.recruit_rider()

    def tick(self, steps=1):
        """Advance the simulation by a number of ticks.

        Args:
            steps (int): Number of ticks to run.

        Returns:
            list: Orders completed during these ticks.
        """
        completed = []
        for _ in range(max(0, int(steps))):
            if not self.running:
                break
            completed.extend(self._advance_one_tick())
        return completed

    def _advance_one_tick(self):
        """Run a single simulation tick for all riders.

        Each rider is moved inside its own error guard; a failing rider is reset
        so the rest of the simulation continues. Operating costs and delivery
        fees are applied here.

        Returns:
            list: Orders completed in this tick.
        """
        globalvar.set_value("time", self.time + 1)
        completed = []
        for rider in list(self.riders):
            try:
                completed.extend(rider.move())
            except Exception:  # pylint: disable=broad-except
                logger.exception("Error while moving rider %d", rider.rider_id)
                rider.reset_after_error()

        busy = sum(1 for r in self.riders if r.state != 0)
        if busy:
            self.add_funds(-config.RIDER_OPERATING_COST * busy)
        if completed:
            self.add_funds(config.DELIVERY_FEE * len(completed))
        return completed

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "time": self.time,
            "funds": self.funds,
            "parameters": {name: getattr(config, name)
                           for name in config.TUNABLE_PARAMS},
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
        }

    def save_state(self, path=None):
        """Write the system snapshot to a JSON file.

        Args:
            path (str | None): Destination path; defaults to the state file.

        Returns:
            str: The path written.

        Raises:
            OSError: If the file cannot be written.
        """
        path = path or config.DEFAULT_STATE_FILE
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("State saved to %s", path)
        return path
