"""System-level resource and state management for the dispatch simulator.

``SystemManager`` owns the system funds, the rider list, the rider id counter,
the running flag and the simulated clock. All state lives in ``globalvar``.
"""

import json
import logging

import globalvar
from path_planner import PathPlanner
from rider import Rider, STATE_IDLE

logger = logging.getLogger(__name__)

DEFAULT_SPAWN_TARGET = (400, 400)


def init_system():
    """Initialise all global variables to their startup values.

    Sets the system funds, empty rider list, rider id counter at 0, running
    flag True, the simulated clock at 0, the empty order history and the
    default configuration.
    """
    globalvar._init()
    logger.info("System initialised with funds %s", globalvar.get_value("funds"))


class SystemManager:
    """Manages funds, riders, the simulated clock and persistence.

    Riders are recruited automatically when the existing fleet is fully busy,
    funds allow it and the fleet has not reached ``max_riders``.
    """

    def __init__(self):
        """Create a manager, initialising global state if it is missing."""
        if globalvar.get_value("riders") is None:
            init_system()

    @property
    def config(self):
        """Return the live configuration dictionary."""
        return globalvar.get_value("config")

    @property
    def funds(self):
        """Current system fund balance (may be negative)."""
        return globalvar.get_value("funds", 0)

    @property
    def riders(self):
        """The live rider list."""
        return globalvar.get_value("riders")

    @property
    def time(self):
        """Current simulated tick."""
        return globalvar.get_value("time", 0)

    @property
    def running(self):
        """True while the main loop should keep running."""
        return globalvar.get_value("running", False)

    def stop(self):
        """Request that the main loop terminates."""
        globalvar.set_value("running", False)

    def credit(self, amount):
        """Add ``amount`` to the system funds."""
        globalvar.set_value("funds", self.funds + int(amount))

    def debit(self, amount):
        """Subtract ``amount`` from the system funds (the balance may go negative)."""
        globalvar.set_value("funds", self.funds - int(amount))

    def can_recruit(self):
        """Return True if another rider can be recruited now."""
        return (
            len(self.riders) < int(self.config["max_riders"])
            and self.funds >= int(self.config["recruit_cost"])
        )

    def has_idle_rider(self):
        """Return True if at least one rider has no assigned orders."""
        return any(not rider.orders for rider in self.riders)

    def find_spawn_point(self, near=None):
        """Choose a road intersection for a new rider.

        Prefers unoccupied intersections closest to ``near`` (or the map centre).
        """
        target = tuple(near) if near is not None else DEFAULT_SPAWN_TARGET
        occupied = {(rider.x, rider.y) for rider in self.riders}
        nodes = PathPlanner.all_nodes()
        free = [node for node in nodes if node not in occupied] or nodes
        return min(free, key=lambda node: (PathPlanner.manhattan(node, target), node))

    def recruit_rider(self, near=None):
        """Recruit a new idle rider if funds and capacity allow.

        Args:
            near: Optional ``(x, y)`` point where the rider should appear.

        Returns:
            The new Rider, or None if recruitment is not possible.
        """
        if not self.can_recruit():
            logger.info("Recruitment skipped: funds=%s riders=%s", self.funds, len(self.riders))
            return None
        rider_id = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        x, y = self.find_spawn_point(near)
        rider = Rider(rider_id, x, y)
        self.debit(self.config["recruit_cost"])
        self.riders.append(rider)
        logger.info("Recruited rider %s at (%s, %s)", rider_id, x, y)
        return rider

    def remove_rider(self, rider_id):
        """Remove an idle rider from the fleet.

        Returns:
            True if the rider was removed, False if it is missing or busy.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if rider.orders:
                    return False
                self.riders.remove(rider)
                return True
        return False

    def tick(self):
        """Advance the simulated clock by one unit and move every rider."""
        globalvar.set_value("time", self.time + 1)
        for rider in list(self.riders):
            rider.move()

    def check_consistency(self):
        """Verify system-wide invariants.

        Returns:
            List of human-readable problem descriptions (empty if healthy).
        """
        issues = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            issues.extend(rider.check())
        counter = int(globalvar.get_value("rider_id_counter", 0))
        if seen_ids and max(seen_ids) > counter:
            issues.append("rider id counter is behind the largest rider id")
        return issues

    def repair_state(self):
        """Attempt to recover from inconsistent state.

        Returns:
            List of messages describing the repairs performed.
        """
        messages = []
        for rider in self.riders:
            messages.extend(rider.repair())
        return messages

    def snapshot(self):
        """Return the full system state as a JSON-serialisable dictionary."""
        return {
            "time": self.time,
            "funds": self.funds,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "config": dict(self.config),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in globalvar.get_value("orders", [])],
        }

    def save_state(self, path):
        """Write the system snapshot to ``path`` as JSON.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        logger.info("State saved to %s", path)

    def load_config(self, path):
        """Load system parameters from a JSON configuration file.

        Recognised keys: ``initial_funds``, ``recruit_cost``, ``max_riders``,
        ``delivery_fee`` and ``funds``. Unknown keys are ignored.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the JSON content is not an object of integers.
        """
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")
        config = self.config
        for key in ("initial_funds", "recruit_cost", "max_riders", "delivery_fee"):
            if key in data:
                config[key] = int(data[key])
        if "funds" in data:
            globalvar.set_value("funds", int(data["funds"]))
        logger.info("Configuration loaded from %s", path)
