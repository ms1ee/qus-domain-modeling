"""System state management: funds, riders, ticks and persistence."""

import json
import logging
import os

from globalvar import _init, get_value, set_value
from rider import Rider

LOGGER = logging.getLogger(__name__)

INITIAL_FUNDS = 1000
RECRUIT_MIN_FUNDS = 300
RECRUIT_COST = 500


class SystemManager:
    """Manages funds, rider resources, simulated time and system state.

    All state is kept in the globalvar store so other modules can read it.
    """

    def __init__(self):
        """Attach to the global store, creating the rider list if needed."""
        if get_value("riders") is None:
            set_value("riders", [])

    @property
    def funds(self):
        """Return the current system funds."""
        return get_value("funds", 0)

    @funds.setter
    def funds(self, value):
        """Set the system funds (may be negative)."""
        set_value("funds", int(value))

    @property
    def rider_id_counter(self):
        """Return the last issued rider ID."""
        return get_value("rider_id_counter", 0)

    @property
    def running_state(self):
        """Return the main loop running flag."""
        return get_value("running_state", True)

    @running_state.setter
    def running_state(self, value):
        """Set the main loop running flag."""
        set_value("running_state", bool(value))

    @property
    def current_tick(self):
        """Return the simulated time in ticks."""
        return get_value("current_tick", 0)

    @property
    def riders(self):
        """Return the dynamic list of riders."""
        return get_value("riders")

    def idle_rider_count(self):
        """Return the number of riders that are currently idle."""
        return sum(1 for rider in self.riders if rider.is_idle())

    def create_rider(self):
        """Create a new rider at the default location and register it.

        Returns:
            The newly created Rider.
        """
        set_value("rider_id_counter", self.rider_id_counter + 1)
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        LOGGER.info("Created rider %d", rider.rider_id)
        return rider

    def try_recruit(self, pending_orders):
        """Recruit a rider if funds and demand allow.

        Trigger: funds >= 300 and pending orders > idle riders.
        Cost: 500 deducted from funds.

        Args:
            pending_orders: Number of orders waiting for assignment.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        if self.funds < RECRUIT_MIN_FUNDS:
            return None
        if pending_orders <= self.idle_rider_count():
            return None
        self.funds = self.funds - RECRUIT_COST
        rider = self.create_rider()
        LOGGER.info("Recruited rider %d (funds now %d)", rider.rider_id, self.funds)
        return rider

    def tick(self):
        """Advance simulated time by one tick and move every rider.

        Returns:
            The new current tick value.
        """
        set_value("current_tick", self.current_tick + 1)
        for rider in list(self.riders):
            rider.move()
        return self.current_tick

    def stop(self):
        """Request the main loop to stop."""
        self.running_state = False

    def snapshot(self, orders=None):
        """Return a JSON-serialisable snapshot of the system.

        Args:
            orders: Optional iterable of Order objects to include.

        Returns:
            Dictionary with funds, counters, riders and orders.
        """
        return {
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "current_tick": self.current_tick,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in (orders or [])],
        }

    def save_state(self, path, orders=None):
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.
            orders: Optional iterable of Order objects to include.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(orders), handle, indent=2)
        LOGGER.info("System state saved to %s", path)


def init_system():
    """Initialise global variables and return the system manager.

    Sets system funds to 1000, an empty rider list, rider ID counter 0,
    running state True and tick 0.

    Returns:
        A SystemManager instance.
    """
    _init()
    system = SystemManager()
    LOGGER.info("System initialised with funds %d", system.funds)
    return system


def load_config(path):
    """Load optional JSON configuration parameters.

    Args:
        path: Path to the configuration file.

    Returns:
        Dictionary of parameters (empty if the file is missing or invalid).
    """
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            return data
        LOGGER.warning("Configuration %s is not a JSON object", path)
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.warning("Could not read configuration %s: %s", path, exc)
    return {}
