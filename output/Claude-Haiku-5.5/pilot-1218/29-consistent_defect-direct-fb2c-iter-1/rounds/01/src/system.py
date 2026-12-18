"""System-level resource management: funds, riders and global state."""
import json
import logging
import os

import globalvar
from rider import Rider, STATE_IDLE

logger = logging.getLogger(__name__)

PARAMETER_KEYS = ("initial_funds", "recruit_min_funds",
                  "recruit_cost", "rider_speed")


def init_system(config_path=None):
    """Initialise global variables and return a SystemManager.

    Args:
        config_path: Optional JSON configuration file. Missing files are
            ignored; invalid files are logged and defaults are kept.

    Returns:
        A ready-to-use SystemManager instance.
    """
    globalvar._init()
    manager = SystemManager()
    if config_path and os.path.exists(config_path):
        try:
            manager.load_config(config_path)
        except (OSError, ValueError) as exc:
            logger.error("Could not load configuration %s: %s", config_path, exc)
    manager.funds = globalvar.get_value("initial_funds", 1000)
    return manager


class SystemManager:
    """Manages funds, the rider list, recruitment and the simulation clock."""

    @property
    def funds(self):
        """Current system funds (int, may be negative)."""
        return globalvar.get_value("funds", 0)

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def riders(self):
        """The dynamic list of Rider objects."""
        return globalvar.get_value("riders")

    @property
    def running(self):
        """Main loop control flag."""
        return bool(globalvar.get_value("running", False))

    @property
    def time(self):
        """Current simulation tick."""
        return int(globalvar.get_value("time", 0))

    def next_rider_id(self):
        """Issue the next unique rider ID.

        Returns:
            Newly issued integer ID.
        """
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        return counter

    def find_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_riders(self):
        """Return riders whose state is idle."""
        return [r for r in self.riders if r.state == STATE_IDLE]

    def recruit_rider(self):
        """Create a new rider and deduct the recruitment cost.

        Returns:
            The newly created Rider.
        """
        rider = Rider(self.next_rider_id())
        self.riders.append(rider)
        self.funds = self.funds - int(globalvar.get_value("recruit_cost", 500))
        logger.info("Recruited rider %d; funds now %d", rider.rider_id, self.funds)
        return rider

    def maybe_recruit(self, pending_count):
        """Recruit a rider if funds allow and demand exceeds idle capacity.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            The new Rider, or None when no recruitment happened.
        """
        min_funds = int(globalvar.get_value("recruit_min_funds", 300))
        idle = len(self.idle_riders())
        if self.funds >= min_funds and pending_count > idle:
            return self.recruit_rider()
        return None

    def remove_rider(self, rider_id):
        """Remove an idle rider with no active orders.

        Args:
            rider_id: ID of the rider to remove.

        Returns:
            True if removed, False otherwise.
        """
        rider = self.find_rider(rider_id)
        if rider is None or rider.state != STATE_IDLE or rider.active_orders():
            return False
        self.riders.remove(rider)
        logger.info("Removed rider %d", rider_id)
        return True

    def tick(self):
        """Advance the simulation clock by one tick and move every rider.

        A failure in one rider is logged and does not stop the others.
        """
        globalvar.set_value("time", self.time + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Error while moving rider %s", rider.rider_id)

    def check_consistency(self):
        """Repair inconsistent rider states.

        Returns:
            List of human-readable descriptions of repairs made.
        """
        fixes = []
        for rider in self.riders:
            if rider.state != STATE_IDLE and not rider.active_orders():
                rider.state = STATE_IDLE
                fixes.append(f"Rider {rider.rider_id} reset to idle")
        return fixes

    def snapshot(self):
        """Return a dictionary describing the complete system state."""
        return {
            "funds": self.funds,
            "time": self.time,
            "running": self.running,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
            "parameters": {k: globalvar.get_value(k) for k in PARAMETER_KEYS},
        }

    def save_state(self, path):
        """Write the system state to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        logger.info("State saved to %s", path)

    def load_config(self, path):
        """Load system parameters from a JSON configuration file.

        Only keys listed in PARAMETER_KEYS are applied.

        Args:
            path: Configuration file path.

        Returns:
            The parsed configuration dictionary.

        Raises:
            ValueError: If the file content is not a JSON object.
            OSError: If the file cannot be read.
        """
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration must be a JSON object")
        for key in PARAMETER_KEYS:
            if key in data:
                globalvar.set_value(key, int(data[key]))
        return data
