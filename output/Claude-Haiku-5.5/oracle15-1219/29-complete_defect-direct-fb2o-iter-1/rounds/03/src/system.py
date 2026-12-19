"""System lifecycle: configuration, funds, rider recruitment and clock.

The SystemManager owns the simulation clock, the automatic recruitment
policy (a rider is hired whenever funds reach the threshold), persistence
and consistency checks.
"""

import copy
import json
import logging
import os

import globalvar
from rider import Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 300,
    "hire_threshold": 300,
    "hire_cost": 300,
    "order_fee": 150,
    "fuel_divisor": 20,
    "default_speed": 100,
    "max_ticks_per_order": 5000,
    "config_file": "config.json",
    "save_file": "state.json",
}


def load_config(path=None):
    """Load system parameters, falling back to defaults.

    Values from the JSON file override defaults only when the key exists
    and the value type matches the default type.

    Args:
        path: Optional path to a JSON configuration file.

    Returns:
        dict with the effective configuration.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    path = path or DEFAULT_CONFIG["config_file"]
    if not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s: %s", path, exc)
        return config
    if isinstance(data, dict):
        for key, value in data.items():
            if key in config and type(value) is type(config[key]):
                config[key] = value
    return config


class SystemManager:
    """Manages funds, riders, the simulation clock and system state."""

    def __init__(self, config):
        """Create the manager and publish funds and config globally.

        Args:
            config: Effective configuration dict.
        """
        self.config = config
        globalvar.set_value("config", config)
        globalvar.set_value("funds", int(config["initial_funds"]))

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def funds(self):
        """Current fund balance (integer, may be negative)."""
        return globalvar.get_value("funds", 0)

    @property
    def riders(self):
        """Live list of riders."""
        return globalvar.get_value("riders", [])

    @property
    def current_tick(self):
        """Current simulated tick."""
        return globalvar.get_value("tick", 0)

    def add_funds(self, amount):
        """Add ``amount`` (may be negative) to the fund balance."""
        globalvar.set_value("funds", self.funds + int(amount))

    # ------------------------------------------------------------------
    # Riders
    # ------------------------------------------------------------------
    def create_rider(self):
        """Create a new idle rider with an auto-incremented ID.

        Returns:
            The newly created Rider.
        """
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter, speed=int(self.config["default_speed"]))
        self.riders.append(rider)
        logger.info("Rider #%d recruited", counter)
        return rider

    def recruit_if_needed(self):
        """Hire riders while funds are at or above the threshold.

        Each hire deducts ``hire_cost`` from funds.

        Returns:
            list of newly hired Rider objects (empty if none).
        """
        hired = []
        threshold = int(self.config["hire_threshold"])
        cost = int(self.config["hire_cost"])
        if cost <= 0:
            return hired
        while self.funds >= threshold:
            globalvar.set_value("funds", self.funds - cost)
            hired.append(self.create_rider())
        return hired

    # ------------------------------------------------------------------
    # Simulation clock
    # ------------------------------------------------------------------
    def tick(self):
        """Advance the simulation by one tick.

        Every rider moves once. Exceptions in one rider are logged and that
        rider is repaired, so the rest of the simulation keeps running.
        """
        globalvar.set_value("tick", self.current_tick + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recovery boundary
                logger.exception("Rider #%d failed during tick", rider.rider_id)
                rider.recover()
        self.recruit_if_needed()

    def run_until(self, predicate, max_ticks):
        """Tick until ``predicate()`` is true or ``max_ticks`` is reached.

        Args:
            predicate: Callable returning bool.
            max_ticks: Maximum number of ticks to execute.

        Returns:
            True if the predicate became true, False otherwise.
        """
        executed = 0
        while True:
            if predicate():
                return True
            if executed >= max_ticks:
                return False
            self.tick()
            executed += 1

    # ------------------------------------------------------------------
    # Consistency and persistence
    # ------------------------------------------------------------------
    def verify_and_repair(self):
        """Check system state and repair inconsistencies.

        Returns:
            list[str] describing each repaired issue (empty when healthy).
        """
        issues = []
        if not isinstance(self.funds, int):
            globalvar.set_value("funds", 0)
            issues.append("funds were not an integer; reset to 0")
        seen = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id #{rider.rider_id} detected")
            seen.add(rider.rider_id)
            issues.extend(rider.recover())
        return issues

    def save_state(self, path):
        """Write system parameters, riders and order history as JSON.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        state = {
            "config": self.config,
            "funds": self.funds,
            "tick": self.current_tick,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [
                order.to_dict()
                for order in globalvar.get_value("orders", []) or []
            ],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(state, handle, indent=2)
        logger.info("State saved to %s", path)


def init_system(config_path=None):
    """Initialize global state, configuration and the initial rider.

    The rider list starts empty; the recruitment mechanism then runs once
    with the initial funds, which hires the first rider.

    Args:
        config_path: Optional configuration file path.

    Returns:
        The SystemManager instance.
    """
    globalvar._init()
    config = load_config(config_path)
    manager = SystemManager(config)
    globalvar.set_value("system", manager)
    manager.recruit_if_needed()
    logger.info("System initialized with %d rider(s)", len(manager.riders))
    return manager
