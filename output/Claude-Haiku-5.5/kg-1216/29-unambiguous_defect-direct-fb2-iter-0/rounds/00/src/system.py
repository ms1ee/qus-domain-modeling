"""System initialisation, configuration, rider recruitment and clock."""

import json
import logging
import os

import globalvar
from rider import Rider, STATE_IDLE

logger = logging.getLogger(__name__)

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CONFIG_PATH = os.path.join(_PROJECT_ROOT, "config.json")

_CONFIG_TYPES = {
    "initial_funds": int,
    "recruit_cost": int,
    "max_riders": int,
    "delivery_fee": int,
}


def load_config(path=DEFAULT_CONFIG_PATH):
    """Load system parameters from a JSON file, falling back to defaults.

    Unknown keys are ignored and invalid values are replaced by defaults.
    The loaded configuration is stored in the global variable ``config`` and
    the fund balance is set to ``initial_funds``.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        dict: The effective configuration.
    """
    config = dict(globalvar.DEFAULT_CONFIG)
    if path and os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError) as exc:
            logger.error("Could not read config %s: %s", path, exc)
            data = {}
        if not isinstance(data, dict):
            logger.error("Config %s must contain a JSON object", path)
            data = {}
        for key, converter in _CONFIG_TYPES.items():
            if key in data:
                try:
                    config[key] = converter(data[key])
                except (TypeError, ValueError):
                    logger.warning("Invalid value for %s; using default", key)
    if config["max_riders"] < 1:
        logger.warning("max_riders must be >= 1; using default")
        config["max_riders"] = globalvar.DEFAULT_CONFIG["max_riders"]
    if config["recruit_cost"] < 0:
        logger.warning("recruit_cost must be >= 0; using default")
        config["recruit_cost"] = globalvar.DEFAULT_CONFIG["recruit_cost"]
    globalvar.set_value("config", config)
    globalvar.set_value("funds", config["initial_funds"])
    logger.info("Configuration loaded: %s", config)
    return config


def init_system(config_path=DEFAULT_CONFIG_PATH):
    """Initialise all global state and load configuration.

    Args:
        config_path: Optional path to the JSON configuration file.
    """
    globalvar._init()
    load_config(config_path)
    logger.info("System initialised")


class SystemManager:
    """Core coordinator for funds, riders, recruitment and simulated time."""

    def __init__(self):
        """Create a manager operating on the current global state."""
        self._last_consistency_report = []

    @property
    def funds(self):
        """Current fund balance (integer, may be negative)."""
        return globalvar.get_value("funds", 0)

    @property
    def riders(self):
        """The dynamic list of riders."""
        return globalvar.get_value("riders", [])

    @property
    def tick(self):
        """Current simulated time in ticks."""
        return globalvar.get_value("tick", 0)

    @property
    def config(self):
        """Effective system configuration dictionary."""
        return globalvar.get_value("config", dict(globalvar.DEFAULT_CONFIG))

    def is_running(self):
        """Return the main-loop control flag."""
        return bool(globalvar.get_value("running", False))

    def stop(self):
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)
        logger.info("System stop requested")

    def can_afford_recruit(self):
        """Check funds and rider cap for recruiting one more rider."""
        return (self.funds >= self.config["recruit_cost"]
                and len(self.riders) < self.config["max_riders"])

    def recruit_rider(self):
        """Create and register a new rider if funds and capacity allow.

        Returns:
            Rider or None: The new rider, or None when recruitment is blocked.
        """
        if not self.can_afford_recruit():
            logger.info("Recruitment blocked (funds=%s, riders=%d)",
                        self.funds, len(self.riders))
            return None
        rider_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        globalvar.set_value("funds", self.funds - self.config["recruit_cost"])
        rider = Rider(rider_id)
        self.riders.append(rider)
        logger.info("Recruited rider %d", rider_id)
        return rider

    def ensure_capacity(self):
        """Recruit a rider only when no rider is idle.

        Returns:
            Rider or None: The newly recruited rider, or None if no recruit
            was needed or possible.
        """
        if any(rider.is_idle for rider in self.riders):
            return None
        return self.recruit_rider()

    def remove_rider(self, rider_id):
        """Remove an idle rider from the pool.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            bool: True if the rider was removed.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if not rider.is_idle:
                    raise RuntimeError(f"rider {rider_id} is busy")
                self.riders.remove(rider)
                logger.info("Removed rider %d", rider_id)
                return True
        return False

    def advance(self, ticks=1):
        """Advance simulated time and move every rider.

        Args:
            ticks: Number of ticks to simulate.

        Returns:
            list[dict]: All events produced, in chronological order.
        """
        events = []
        for _ in range(ticks):
            globalvar.set_value("tick", self.tick + 1)
            for rider in list(self.riders):
                events.extend(rider.move())
        return events

    def check_consistency(self):
        """Verify and repair the state of riders and orders.

        Returns:
            list[str]: Human readable descriptions of problems found.
        """
        problems = []
        if not isinstance(self.funds, int):
            problems.append("funds is not an integer; resetting to 0")
            globalvar.set_value("funds", 0)
        ids = [rider.rider_id for rider in self.riders]
        if len(ids) != len(set(ids)):
            problems.append("duplicate rider IDs detected")
        for rider in self.riders:
            if rider.state != STATE_IDLE and not rider.orders:
                problems.append(f"rider {rider.rider_id} was busy without "
                                "orders; reset to idle")
                rider.state = STATE_IDLE
                rider.route = []
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    problems.append(f"order {order.id} is listed under rider "
                                    f"{rider.rider_id} but assigned to "
                                    f"{order.rider_id}")
        for problem in problems:
            logger.warning("Consistency: %s", problem)
        self._last_consistency_report = problems
        return problems

    def to_dict(self):
        """Serialise system parameters, riders and orders.

        Returns:
            dict: JSON-compatible snapshot of the simulation.
        """
        return {
            "config": dict(self.config),
            "funds": self.funds,
            "tick": self.tick,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict()
                       for order in globalvar.get_value("orders", [])],
        }

    def save_state(self, path):
        """Write the simulation snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("State saved to %s", path)
