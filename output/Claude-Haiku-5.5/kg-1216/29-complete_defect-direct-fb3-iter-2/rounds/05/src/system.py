"""System initialisation, funds management, rider recruitment and simulation clock."""

import json
import logging
import os

from globalvar import _init, get_value, set_value
from rider import IDLE, Rider

logger = logging.getLogger(__name__)

CONFIG_FILE = "dispatch_config.json"
STATE_FILE = "dispatch_state.json"

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "max_riders": 20,
    "rider_speed": 10,
    "max_orders_per_rider": 3,
    "delivery_fee_base": 50,
    "spawn_x": 400,
    "spawn_y": 400,
}


def load_config(config_path=None):
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        config_path: Path of the JSON configuration file. Defaults to CONFIG_FILE.

    Returns:
        Dictionary of system parameters with defaults applied for missing keys.
    """
    config = dict(DEFAULT_CONFIG)
    path = config_path or CONFIG_FILE
    if not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            for key in DEFAULT_CONFIG:
                if key in data:
                    config[key] = int(data[key])
        else:
            logger.warning("Configuration file %s is not a JSON object", path)
    except (OSError, ValueError, TypeError) as exc:
        logger.warning("Could not load configuration %s: %s", path, exc)
    return config


def init_system(config_path=None):
    """Initialise global state and recruit the starting riders.

    Resets the global variable store, loads the configuration, sets the
    starting funds, sets the running flag, and recruits riders while the
    funds allow it.

    Args:
        config_path: Optional path to the configuration JSON file.
    """
    _init()
    config = load_config(config_path)
    set_value("config", config)
    set_value("funds", int(config["initial_funds"]))
    set_value("running", True)
    set_value("tick", 0)
    manager = SystemManager()
    while manager.try_recruit():
        pass
    logger.info("System initialised with %d rider(s)", len(manager.riders))


class SystemManager:
    """Core manager for funds, riders, the simulation clock and persistence."""

    def __init__(self):
        """Bind the manager to the configuration stored in global variables."""
        self.config = get_value("config") or dict(DEFAULT_CONFIG)

    @property
    def funds(self):
        """Return the current system funds (may be negative)."""
        return get_value("funds", 0)

    @property
    def riders(self):
        """Return the dynamic list of riders."""
        return get_value("riders", [])

    @property
    def running(self):
        """Return the running flag that controls the main loop."""
        return get_value("running", True)

    def stop(self):
        """Clear the running flag so the main loop exits."""
        set_value("running", False)

    def add_funds(self, amount):
        """Add an amount (possibly negative) to system funds.

        Args:
            amount: Integer amount to add.

        Returns:
            The updated funds balance.
        """
        set_value("funds", self.funds + int(amount))
        return self.funds

    def create_rider(self):
        """Create a new idle rider with a unique ID and add it to the rider list.

        Returns:
            The newly created Rider.
        """
        rider_id = get_value("rider_id_counter", 0) + 1
        set_value("rider_id_counter", rider_id)
        rider = Rider(
            rider_id,
            x=int(self.config["spawn_x"]),
            y=int(self.config["spawn_y"]),
            speed=int(self.config["rider_speed"]),
        )
        self.riders.append(rider)
        logger.info("Rider %d recruited", rider_id)
        return rider

    def try_recruit(self):
        """Recruit one rider if funds reach the threshold and capacity allows.

        The recruitment cost is deducted from the funds.

        Returns:
            True if a rider was created, otherwise False.
        """
        if self.funds < int(self.config["recruit_threshold"]):
            return False
        if len(self.riders) >= int(self.config["max_riders"]):
            return False
        self.add_funds(-int(self.config["recruit_cost"]))
        self.create_rider()
        return True

    def remove_rider(self, rider_id):
        """Remove an idle rider with no assigned orders.

        Args:
            rider_id: ID of the rider to remove.

        Returns:
            True if the rider was removed, False if it was not found or busy.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if rider.state != IDLE or rider.orders:
                    return False
                self.riders.remove(rider)
                logger.info("Rider %d removed", rider_id)
                return True
        return False

    def tick(self, steps=1):
        """Advance the simulated clock by one or more ticks.

        Each tick increments the clock, moves every rider once, and gives the
        system a chance to recruit. An exception in one rider's movement is
        logged and recovered so the other riders keep running.

        Args:
            steps: Number of ticks to simulate.

        Returns:
            The simulated tick after the last step.
        """
        for _ in range(int(steps)):
            set_value("tick", get_value("tick", 0) + 1)
            for rider in list(self.riders):
                try:
                    rider.move()
                except Exception:  # pragma: no cover - defensive recovery
                    logger.exception("Error moving rider %d; recovering", rider.rider_id)
                    self._recover_rider(rider)
            self.try_recruit()
        return get_value("tick", 0)

    @staticmethod
    def _recover_rider(rider):
        """Reset a rider to a consistent state after an unexpected error."""
        rider.path = []
        if not rider.orders:
            rider.state = IDLE

    def snapshot(self):
        """Return a summary of the current system state.

        Returns:
            Dictionary with tick, funds, rider count and running flag.
        """
        return {
            "tick": get_value("tick", 0),
            "funds": self.funds,
            "rider_count": len(self.riders),
            "running": self.running,
        }

    def save_state(self, path=None):
        """Persist configuration, funds, riders and order history as JSON.

        Args:
            path: Destination file path. Defaults to STATE_FILE.

        Returns:
            The path that was written.
        """
        target = path or STATE_FILE
        state = {
            "config": self.config,
            "funds": self.funds,
            "tick": get_value("tick", 0),
            "rider_id_counter": get_value("rider_id_counter", 0),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in get_value("orders", [])],
        }
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(state, handle, indent=2)
        logger.info("State saved to %s", target)
        return target
