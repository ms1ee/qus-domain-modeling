"""System initialization, funds, rider recruitment, and state persistence."""

import json
import logging
import os

import globalvar
from path_planner import MAP_SIZE, CELL_SIZE, GRID_SIZE
from rider import RIDER_IDLE, create_rider

logger = logging.getLogger(__name__)

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "config.json")

DEFAULT_CONFIG = {
    "initial_funds": 0,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "order_fee": 100,
    "default_speed": 50,
}


def load_config(path=CONFIG_PATH):
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Path of the JSON configuration file.

    Returns:
        Dictionary of configuration parameters.
    """
    config = dict(DEFAULT_CONFIG)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            for key in DEFAULT_CONFIG:
                value = data.get(key)
                if isinstance(value, int) and not isinstance(value, bool):
                    config[key] = value
    except FileNotFoundError:
        logger.info("Config file %s not found; using defaults.", path)
    except (OSError, ValueError) as exc:
        logger.warning("Could not read config %s: %s", path, exc)
    return config


def init_system(config_path=CONFIG_PATH):
    """Initialise global variables and return the system manager.

    Args:
        config_path: Path of the JSON configuration file.

    Returns:
        A SystemManager instance.
    """
    globalvar._init()
    config = load_config(config_path)
    globalvar.set_value("config", config)
    globalvar.set_value("funds", config["initial_funds"])
    globalvar.set_value("riders", [])
    globalvar.set_value("orders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("order_counter", 0)
    globalvar.set_value("is_running", True)
    globalvar.set_value("simulated_time", 0)
    return SystemManager()


class SystemManager:
    """Owns system funds, the rider list, and the simulation clock.

    Attributes are backed by the global variable store so that all modules
    see the same values.
    """

    grid_size = GRID_SIZE
    cell_size = CELL_SIZE
    map_size = MAP_SIZE

    @property
    def funds(self):
        """System funds (int, may be negative)."""
        return int(globalvar.get_value("funds") or 0)

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def riders(self):
        """Dynamic list of riders."""
        return globalvar.get_value("riders")

    @property
    def rider_id_counter(self):
        """Last issued rider id."""
        return int(globalvar.get_value("rider_id_counter") or 0)

    @property
    def is_running(self):
        """Main loop control flag."""
        return bool(globalvar.get_value("is_running"))

    @is_running.setter
    def is_running(self, value):
        globalvar.set_value("is_running", bool(value))

    @property
    def simulated_time(self):
        """Current simulation tick."""
        return int(globalvar.get_value("simulated_time") or 0)

    def stop(self):
        """Request the main loop to terminate."""
        self.is_running = False

    def tick(self, steps=1):
        """Advance the simulation by ``steps`` ticks.

        Args:
            steps: Number of ticks to run.
        """
        for _ in range(steps):
            self._advance_one_tick()

    def _advance_one_tick(self):
        """Run a single simulation tick."""
        globalvar.set_value("simulated_time", self.simulated_time + 1)
        for rider in list(self.riders):
            rider.move()
        self.check_recruitment()

    def check_recruitment(self):
        """Recruit a new rider when funds reach the threshold.

        The recruitment cost is deducted from the funds.

        Returns:
            The new Rider, or None if no rider was recruited.
        """
        threshold = globalvar.get_config("recruit_threshold", 300)
        cost = globalvar.get_config("recruit_cost", 300)
        if self.funds >= threshold:
            self.funds = self.funds - cost
            rider = create_rider()
            return rider
        return None

    def repair_state(self):
        """Fix inconsistent rider states after an unexpected failure.

        Returns:
            Number of repairs performed.
        """
        fixes = 0
        for rider in self.riders:
            if rider.state == RIDER_IDLE and rider.current_order is not None:
                rider.current_order = None
                fixes += 1
            elif rider.state != RIDER_IDLE and rider.current_order is None:
                rider.state = RIDER_IDLE
                rider.path = []
                fixes += 1
        if not isinstance(globalvar.get_value("funds"), int):
            self.funds = 0
            fixes += 1
        return fixes

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the system.

        Returns:
            Dictionary with time, funds, riders, orders, and config.
        """
        return {
            "simulated_time": self.simulated_time,
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict()
                       for o in globalvar.get_value("orders") or []],
            "config": globalvar.get_value("config"),
        }

    def save_state(self, path):
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
