"""System management: funds, rider recruitment, tick loop and persistence."""

import json
import logging
import os
from copy import deepcopy

from globalvar import DEFAULT_PARAMS, _init, get_value, set_value
from rider import Rider

logger = logging.getLogger(__name__)

DEFAULT_STATE_PATH = "dispatch_state.json"


def init_system():
    """Initialise all global variables to their default values."""
    _init()
    logger.info("System initialised with funds=%s", get_value("funds"))


class SystemManager:
    """Manages system funds, the rider list and the simulation clock."""

    @property
    def params(self):
        """Tunable system parameters dictionary."""
        params = get_value("params")
        if params is None:
            params = deepcopy(DEFAULT_PARAMS)
            set_value("params", params)
        return params

    @property
    def funds(self):
        """Current system funds (integer, may be negative)."""
        return get_value("funds", 0)

    @funds.setter
    def funds(self, value):
        set_value("funds", int(value))

    @property
    def riders(self):
        """The dynamic rider list stored in the global variable store."""
        riders = get_value("riders")
        if riders is None:
            riders = []
            set_value("riders", riders)
        return riders

    @property
    def tick_count(self):
        """Current simulated time in ticks."""
        return get_value("tick", 0)

    def idle_riders(self):
        """Return riders with no active work."""
        return [rider for rider in self.riders if rider.is_idle()]

    def create_rider(self):
        """Create a new rider with a unique ID and add it to the rider list.

        Returns:
            The newly created Rider.
        """
        rider_id = get_value("rider_id_counter", 0) + 1
        set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id)
        self.riders.append(rider)
        logger.info("Recruited rider %s; funds now %s", rider_id, self.funds)
        return rider

    def maybe_recruit(self, pending_count):
        """Recruit a rider when funds allow and pending orders exceed idle riders.

        Args:
            pending_count: Number of orders waiting for assignment.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        if self.funds < self.params["recruit_threshold"]:
            return None
        if pending_count <= len(self.idle_riders()):
            return None
        self.funds = self.funds - self.params["recruit_cost"]
        return self.create_rider()

    def advance(self):
        """Advance the simulation by one tick.

        Every rider moves once. Riders avoid cells occupied by other riders.
        Exceptions raised by a single rider are logged and recovered from so
        that the rest of the system keeps running.

        Returns:
            List of ``(rider_id, log_entry)`` tuples generated this tick.
        """
        set_value("tick", self.tick_count + 1)
        events = []
        riders = list(self.riders)
        for rider in riders:
            others = {other.position for other in riders if other is not rider}
            try:
                entries = rider.move(others)
            except Exception:  # error recovery: keep the simulation alive
                logger.exception("Rider %s failed during move; resetting", rider.rider_id)
                rider.special_case = True
                rider.wait_ticks = 0
                entries = []
            for entry in entries:
                events.append((rider.rider_id, entry))
        return events

    def is_running(self):
        """Return the running flag that controls the main loop."""
        return bool(get_value("running", True))

    def stop(self):
        """Request the main loop to terminate."""
        set_value("running", False)

    def load_config(self, path):
        """Load system parameters from a JSON configuration file.

        Recognised keys: ``initial_funds``, ``recruit_threshold``,
        ``recruit_cost`` (integers). ``initial_funds`` also sets current funds.

        Args:
            path: Path to the JSON file.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the content is malformed.
        """
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration must be a JSON object")
        params = self.params
        for key in DEFAULT_PARAMS:
            if key not in data:
                continue
            value = data[key]
            if not isinstance(value, int) or isinstance(value, bool):
                raise ValueError(f"configuration key '{key}' must be an integer")
            params[key] = value
        if "initial_funds" in data:
            self.funds = params["initial_funds"]
        logger.info("Configuration loaded from %s", path)

    def save_state(self, path=DEFAULT_STATE_PATH):
        """Persist parameters, funds, riders and order history as JSON.

        Args:
            path: Destination file path.

        Returns:
            The path written.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "params": self.params,
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_id_counter": get_value("rider_id_counter", 0),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in (get_value("orders") or [])],
        }
        temp_path = path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(temp_path, path)
        logger.info("State saved to %s", path)
        return path
