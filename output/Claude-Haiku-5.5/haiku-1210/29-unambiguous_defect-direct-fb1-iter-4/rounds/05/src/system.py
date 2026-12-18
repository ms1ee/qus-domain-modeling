"""System initialisation, configuration, fund and rider resource management."""

import json
import logging
import os

import globalvar
from rider import Rider

logger = logging.getLogger(__name__)

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(_SRC_DIR, "config.json")
STATE_FILE = "state.json"

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "rider_cost": 200,
    "max_riders": 20,
    "delivery_fee": 30,
    "load_penalty": 100,
    "max_orders_per_rider": 2,
}


def load_config(path=CONFIG_FILE):
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Dict with all keys of ``DEFAULT_CONFIG``.
    """
    config = dict(DEFAULT_CONFIG)
    if not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            for key in DEFAULT_CONFIG:
                value = data.get(key)
                if isinstance(value, int) and not isinstance(value, bool):
                    config[key] = value
    except (OSError, ValueError) as exc:
        logger.warning("Could not read config %s: %s", path, exc)
    return config


def build_grid_map():
    """Build the 8x8 grid map.

    Returns:
        List of 8 rows; each cell is a dict with ``row``, ``col`` and
        ``center`` (the restaurant/customer location of that cell).
    """
    return [
        [{"row": r, "col": c, "center": (c * 100 + 50, r * 100 + 50)} for c in range(8)]
        for r in range(8)
    ]


def init_system():
    """Initialise the global state and the system parameters.

    Sets system funds, an empty rider list, the rider ID counter (0),
    the running flag (True), the simulated clock (0) and the grid map.
    """
    globalvar._init()
    config = load_config()
    for key, value in config.items():
        if key != "initial_funds":
            globalvar.set_value(key, value)
    globalvar.set_value("funds", config["initial_funds"])
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("time", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("grid_map", build_grid_map())
    logger.info("System initialised with funds=%s", config["initial_funds"])


class SystemManager:
    """Manage funds, the rider list and the simulated clock."""

    @property
    def funds(self):
        """Return the current system fund balance."""
        return globalvar.get_value("funds", 0)

    @property
    def riders(self):
        """Return the live rider list."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def time(self):
        """Return the current simulated tick."""
        return globalvar.get_value("time", 0)

    def is_running(self):
        """Return the system running state."""
        return bool(globalvar.get_value("running", False))

    def stop(self):
        """Set the running flag to False to end the main loop."""
        globalvar.set_value("running", False)

    def can_recruit(self):
        """Return True when a new rider can be recruited normally."""
        cost = globalvar.get_value("rider_cost", 0)
        max_riders = globalvar.get_value("max_riders", 0)
        return len(self.riders) < max_riders and self.funds >= cost

    def _next_rider_id(self):
        """Return an unused rider ID greater than the counter and all existing IDs."""
        counter = globalvar.get_value("rider_id_counter", 0)
        existing = [r.rider_id for r in self.riders]
        return max([counter] + existing) + 1

    def recruit_rider(self, force=False):
        """Create a new rider with a unique ID and add it to the rider list.

        Args:
            force: When True, recruit even if funds are insufficient (funds may
                become negative). Used when no rider exists at all.

        Returns:
            The new Rider, or None when recruitment is not allowed.
        """
        cost = globalvar.get_value("rider_cost", 0)
        max_riders = globalvar.get_value("max_riders", 0)
        if not force and len(self.riders) >= max_riders:
            return None
        if not force and self.funds < cost:
            return None
        rider_id = self._next_rider_id()
        globalvar.set_value("rider_id_counter", rider_id)
        new_rider = Rider(rider_id)
        self.riders.append(new_rider)
        globalvar.set_value("funds", self.funds - cost)
        logger.info("Recruited rider %d (funds now %s)", rider_id, self.funds)
        return new_rider

    def remove_rider(self, rider_id):
        """Remove an idle rider with no orders from the rider list.

        Returns:
            True when the rider was removed.
        """
        for rider in list(self.riders):
            if rider.rider_id == rider_id and rider.state == 0 and not rider.orders:
                self.riders.remove(rider)
                logger.info("Removed rider %d", rider_id)
                return True
        return False

    def tick(self):
        """Advance the simulation by one tick and move every rider.

        A failure in one rider is logged and does not stop the others.
        """
        globalvar.set_value("time", self.time + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - recovery path
                logger.exception("Rider %s failed during tick; resetting", rider.rider_id)
                rider.orders = []
                rider.state = 0

    def snapshot(self):
        """Return a dict describing the whole system state."""
        return {
            "time": self.time,
            "funds": self.funds,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in (globalvar.get_value("orders") or [])],
        }

    def save_state(self, path=STATE_FILE):
        """Persist the system state to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            The path written, or None when writing failed.
        """
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.snapshot(), handle, indent=2)
            logger.info("State saved to %s", path)
            return path
        except OSError as exc:
            logger.error("Failed to save state: %s", exc)
            return None
