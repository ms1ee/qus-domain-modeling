"""System-level resource management: funds, riders, ticks and persistence."""

import json
import logging
import os

import config
import globalvar
from rider import Rider

logger = logging.getLogger(__name__)


def init_system():
    """Initialise global state with default values and start the system."""
    globalvar._init()
    globalvar.set_value("system_running", True)
    logger.info("System initialised with funds=%s", globalvar.get_value("funds"))


def load_config_file(path):
    """Override configuration constants from a JSON file.

    Only existing upper-case attributes of the ``config`` module can be set.

    Args:
        path: Path to a JSON object, e.g. ``{"rider_cost": 400}``.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON is not an object.
    """
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    for key, value in data.items():
        name = str(key).upper()
        if name.startswith("_") or not hasattr(config, name):
            logger.warning("Ignoring unknown configuration key '%s'", key)
            continue
        if isinstance(getattr(config, name), tuple) and isinstance(value, list):
            value = tuple(value)
        setattr(config, name, value)
        logger.info("Configuration '%s' set to %r", name, value)


class SystemManager:
    """Core manager for funds, riders and the simulated clock."""

    def __init__(self):
        """Create the manager and make sure the rider list exists."""
        if globalvar.get_value("riders") is None:
            globalvar.set_value("riders", [])

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def funds(self):
        """Current system fund balance (may be negative)."""
        return globalvar.get_value("funds", 0)

    @property
    def riders(self):
        """The list of Rider objects."""
        return globalvar.get_value("riders", [])

    @property
    def current_tick(self):
        """Simulated time in ticks."""
        return globalvar.get_value("current_tick", 0)

    @property
    def running(self):
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("system_running", True))

    def get_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        return next((r for r in self.riders if r.rider_id == rider_id), None)

    def idle_rider_count(self):
        """Return the number of idle riders."""
        return sum(1 for r in self.riders if r.state == config.STATE_IDLE)

    # ------------------------------------------------------------------
    # Rider lifecycle
    # ------------------------------------------------------------------
    def can_recruit(self):
        """Return True if funds and the rider limit allow recruitment."""
        return self.funds >= config.RIDER_COST and len(self.riders) < config.MAX_RIDERS

    def recruit_rider(self):
        """Recruit a new rider, deducting the recruitment cost.

        Returns:
            The new Rider, or None if recruitment is not possible.
        """
        if not self.can_recruit():
            logger.warning("Recruitment refused (funds=%s, riders=%s)",
                           self.funds, len(self.riders))
            return None
        rider_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id)
        self.riders.append(rider)
        globalvar.set_value("funds", self.funds - config.RIDER_COST)
        logger.info("Recruited rider %s (funds now %s)", rider_id, self.funds)
        return rider

    def remove_rider(self, rider_id):
        """Remove an idle rider with no assigned orders.

        Returns:
            True if the rider was removed, False otherwise.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders:
            return False
        self.riders.remove(rider)
        logger.info("Removed rider %s", rider_id)
        return True

    # ------------------------------------------------------------------
    # Clock and consistency
    # ------------------------------------------------------------------
    def tick(self):
        """Advance the simulation by one tick.

        Every rider moves once.  Exceptions raised by a rider are logged and
        the rider is repaired, so one failure does not stop the simulation.

        Returns:
            Number of riders that changed state during this tick.
        """
        before = {r.rider_id: r.state for r in self.riders}
        globalvar.set_value("current_tick", self.current_tick + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recovery is intentional
                logger.exception("Rider %s failed during tick; recovering", rider.rider_id)
                rider.recover()
        self.verify_consistency()
        return sum(1 for r in self.riders if before.get(r.rider_id) != r.state)

    def verify_consistency(self):
        """Check and repair the system state.

        Returns:
            List of human-readable messages describing repaired problems.
        """
        issues = []
        seen = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)

            before_orders = len(rider.orders)
            rider.orders = [o for o in rider.orders if o.status != "completed"]
            if len(rider.orders) != before_orders:
                issues.append(f"rider {rider.rider_id} held completed orders")

            inconsistent = (
                (rider.state != config.STATE_IDLE and not rider.orders)
                or (rider.state == config.STATE_IDLE and rider.orders)
            )
            if inconsistent:
                issues.append(f"rider {rider.rider_id} state {rider.state} repaired")
                rider.recover()
        for message in issues:
            logger.warning(message)
        return issues

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def snapshot(self):
        """Return a JSON-serialisable snapshot of the system state."""
        return {
            "current_tick": self.current_tick,
            "funds": self.funds,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
        }

    def save_state(self, path):
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        logger.info("State saved to %s", path)
