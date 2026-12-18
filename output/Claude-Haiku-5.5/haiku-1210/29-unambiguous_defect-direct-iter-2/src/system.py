"""System state management: funds, riders, simulated time and persistence."""

import json
import logging
import os

import globalvar
from config import INITIAL_FUNDS, MAX_RIDERS, RIDER_RECRUIT_COST
from rider import Rider

logger = logging.getLogger("dispatch.system")


class SystemManager:
    """Owns the funds, the rider list, the rider ID counter and simulated time.

    Attributes:
        funds: Integer system funds (may be negative).
        recruit_cost: Fixed cost deducted per recruited rider.
        max_riders: Maximum number of riders that may be employed.
        rider_id_counter: Last issued rider ID (auto-incrementing).
        running: Main loop control flag.
        time: Current simulated tick.
    """

    def __init__(
        self,
        initial_funds=INITIAL_FUNDS,
        recruit_cost=RIDER_RECRUIT_COST,
        max_riders=MAX_RIDERS,
    ):
        """Create the system manager and register it in globalvar.

        Args:
            initial_funds: Starting funds.
            recruit_cost: Cost deducted per recruited rider.
            max_riders: Maximum concurrent riders.
        """
        self.funds = int(initial_funds)
        self.recruit_cost = int(recruit_cost)
        self.max_riders = int(max_riders)
        self.rider_id_counter = 0
        self.running = True
        self.time = 0
        globalvar.set_value("riders", [])
        globalvar.set_value("orders", [])
        globalvar.set_value("time", 0)
        globalvar.set_value("system", self)

    # ------------------------------------------------------------------
    # Rider management
    # ------------------------------------------------------------------
    def riders(self):
        """Return the live rider list."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    def can_recruit(self):
        """True when funds cover the recruit cost and the fleet is not full."""
        return self.funds >= self.recruit_cost and len(self.riders()) < self.max_riders

    def recruit_rider(self):
        """Recruit a new rider, deduct the cost and return it.

        Returns:
            The new ``Rider``, or None when recruitment is not possible.
        """
        if not self.can_recruit():
            return None
        self.funds -= self.recruit_cost
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.riders().append(rider)
        logger.info(
            "recruited rider %d (cost %d, funds now %d)",
            rider.rider_id,
            self.recruit_cost,
            self.funds,
        )
        return rider

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def tick(self):
        """Advance the simulation by one unit of time."""
        self.time += 1
        globalvar.set_value("time", self.time)
        for rider in list(self.riders()):
            rider.move()
        self.check_consistency()

    def check_consistency(self):
        """Verify and repair the system state.

        Repairs performed:
            * remove completed orders from rider order lists;
            * reset invalid rider states to idle;
            * reset riders that are busy without orders to idle.

        Returns:
            List of human readable descriptions of the repairs made.
        """
        issues = []
        seen_ids = set()
        for rider in self.riders():
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)

            before = len(rider.orders)
            rider.orders = [o for o in rider.orders if not o.is_completed]
            if len(rider.orders) != before:
                issues.append(f"rider {rider.rider_id}: removed completed orders")

            if rider.state not in (0, 1, 2):
                issues.append(f"rider {rider.rider_id}: invalid state {rider.state}")
                rider.reset_to_idle()
            if rider.state != 0 and not rider.orders:
                issues.append(f"rider {rider.rider_id}: busy without orders")
                rider.reset_to_idle()

        for issue in issues:
            logger.warning("consistency repaired: %s", issue)
        return issues

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def to_dict(self):
        """Return the full system state as a JSON-serialisable dictionary."""
        return {
            "time": self.time,
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "params": {
                "initial_funds": INITIAL_FUNDS,
                "recruit_cost": self.recruit_cost,
                "max_riders": self.max_riders,
            },
            "riders": [r.to_dict() for r in self.riders()],
            "orders": [
                o.to_dict() for o in (globalvar.get_value("orders") or [])
            ],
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
        logger.info("state saved to %s", path)


def _read_params(data):
    """Extract validated parameter overrides from a configuration dictionary."""
    params = {}
    for key in ("initial_funds", "recruit_cost", "max_riders"):
        if key not in data:
            continue
        try:
            value = int(data[key])
        except (TypeError, ValueError):
            logger.warning("ignoring invalid config value for %s", key)
            continue
        if key != "initial_funds" and value < 0:
            logger.warning("ignoring negative config value for %s", key)
            continue
        params[key] = value
    return params


def load_config(path):
    """Load a JSON configuration file.

    Args:
        path: Path to the JSON file.

    Returns:
        The parsed dictionary.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the content is not a JSON object.
    """
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("configuration root must be a JSON object")
    return data


def init_system(config_path=None):
    """Initialise global variables and the system manager.

    Args:
        config_path: Optional JSON configuration file. A missing or invalid
            file is reported as a warning and defaults are used instead.

    Returns:
        The initialised ``SystemManager``.
    """
    globalvar._init()
    params = {
        "initial_funds": INITIAL_FUNDS,
        "recruit_cost": RIDER_RECRUIT_COST,
        "max_riders": MAX_RIDERS,
    }
    if config_path and os.path.exists(config_path):
        try:
            params.update(_read_params(load_config(config_path)))
        except (OSError, ValueError) as exc:
            logger.warning("could not load config %s: %s", config_path, exc)
    return SystemManager(**params)
