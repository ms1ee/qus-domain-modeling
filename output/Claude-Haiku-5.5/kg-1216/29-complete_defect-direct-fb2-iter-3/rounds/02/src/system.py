"""System initialisation, funds, rider recruitment, simulation clock, and persistence."""

import json
import logging
import os

import globalvar
from globalvar import DEFAULT_CONFIG, get_value, set_value
from rider import IDLE, Rider

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")

logger = logging.getLogger(__name__)


class SystemManager:
    """Owns system funds, the rider roster, the simulated clock, and persistence."""

    def config(self, key, default=None):
        """Return a system parameter from the configuration."""
        return (get_value("config") or {}).get(key, default)

    @property
    def funds(self):
        """Current system funds (integer, may be negative)."""
        return get_value("funds")

    @property
    def riders(self):
        """The live rider list."""
        return get_value("riders")

    @property
    def tick(self):
        """Current simulated time."""
        return get_value("tick")

    def add_funds(self, amount):
        """Add ``amount`` (may be negative) to the system funds."""
        set_value("funds", get_value("funds") + int(amount))

    def get_rider(self, rider_id):
        """Return the rider with ``rider_id``, or None."""
        return next((r for r in self.riders if r.rider_id == rider_id), None)

    def recruit_rider(self):
        """Create a new idle rider with the next auto-incremented ID.

        Returns:
            The new Rider, or None when ``max_riders`` has been reached.
        """
        if len(self.riders) >= int(self.config("max_riders", 12)):
            logger.warning("Max rider limit reached; recruitment skipped")
            return None
        counter = get_value("rider_id_counter") + 1
        set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        logger.info("Recruited rider #%d", counter)
        return rider

    def check_recruitment(self):
        """Recruit riders while funds are at or above the threshold.

        Each recruit costs ``recruit_cost`` from funds.

        Returns:
            List of newly created riders, possibly empty.
        """
        new_riders = []
        threshold = int(self.config("recruit_threshold", 300))
        cost = int(self.config("recruit_cost", 300))
        while self.funds >= threshold:
            rider = self.recruit_rider()
            if rider is None:
                break
            self.add_funds(-cost)
            new_riders.append(rider)
        return new_riders

    def advance(self, ticks=1):
        """Run the simulation for ``ticks`` units of time.

        Each rider is moved independently, so one failing rider does not stop
        the others. The error is logged and the simulation continues.

        Args:
            ticks: Number of ticks to simulate.
        """
        for _ in range(ticks):
            for rider in list(self.riders):
                try:
                    rider.move()
                except Exception:  # pragma: no cover - recovery path
                    logger.exception("Rider #%s failed during tick", rider.rider_id)
            set_value("tick", self.tick + 1)

    def check_consistency(self):
        """Repair inconsistent rider and order state.

        Removes completed orders from rider queues, and returns riders with
        no orders to the idle state.

        Returns:
            Number of repairs made.
        """
        fixes = 0
        for rider in self.riders:
            before = len(rider.orders)
            rider.orders[:] = [o for o in rider.orders if o.status != "completed"]
            fixes += before - len(rider.orders)
            if rider.state != IDLE and not rider.orders:
                rider.state = IDLE
                rider.path = []
                rider.special_case = False
                fixes += 1
            if rider.state == IDLE and rider.path:
                rider.path = []
                fixes += 1
        if fixes:
            logger.warning("Consistency check repaired %d issue(s)", fixes)
        return fixes

    def load_config(self, path=CONFIG_PATH):
        """Load system parameters from a JSON file.

        Only keys already present in the configuration are accepted, and each
        value is converted to int.

        Args:
            path: Path to the JSON configuration file.

        Returns:
            True if the file was loaded, False otherwise.
        """
        if not os.path.exists(path):
            logger.warning("Config file %s not found; using defaults", path)
            return False
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError) as exc:
            logger.error("Could not read config %s: %s", path, exc)
            return False
        if not isinstance(data, dict):
            logger.error("Config %s must contain a JSON object", path)
            return False
        config = get_value("config")
        for key, value in data.items():
            if key in config and key in DEFAULT_CONFIG:
                try:
                    config[key] = int(value)
                except (TypeError, ValueError):
                    logger.error("Invalid value for config key %s", key)
        return True

    def save_state(self, path):
        """Write the configuration, funds, riders, and order history to JSON.

        Args:
            path: Destination file path.
        """
        data = {
            "config": get_value("config"),
            "funds": self.funds,
            "tick": self.tick,
            "rider_id_counter": get_value("rider_id_counter"),
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "orders": [o.id for o in r.orders],
                    "special_case": r.special_case,
                    "log": r.log,
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in get_value("orders")],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)


def init_system():
    """Initialise global state, load configuration, and recruit the first rider.

    Returns:
        The SystemManager instance.
    """
    globalvar._init()
    manager = SystemManager()
    manager.load_config()
    set_value("funds", int(manager.config("initial_funds", 300)))
    manager.check_recruitment()
    logger.info("System initialised with funds=%s riders=%d",
                manager.funds, len(manager.riders))
    return manager
