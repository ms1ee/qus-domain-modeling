"""System-level resource management: funds, rider roster, clock, persistence."""

import json
import logging

import globalvar
from globalvar import get_value, set_value
from order_model import STATUS_COMPLETED
from rider import Rider
from settings import (CELL_SIZE, DEFAULT_CONFIG, GRID_DIM, STATE_IDLE)

logger = logging.getLogger(__name__)


def build_grid_map():
    """Build the 8x8 grid map as a list of rows of cell centres."""
    half = CELL_SIZE // 2
    return [[(col * CELL_SIZE + half, row * CELL_SIZE + half)
             for col in range(GRID_DIM)]
            for row in range(GRID_DIM)]


def init_system():
    """Initialise all global parameters to their startup values.

    Sets system funds, an empty rider list, the rider ID counter (0), the
    running flag (True), the simulation clock (0), the order lists, the
    configuration, and the 8x8 grid map.
    """
    globalvar._init()
    set_value("config", dict(DEFAULT_CONFIG))
    set_value("funds", DEFAULT_CONFIG["initial_funds"])
    set_value("riders", [])
    set_value("rider_id_counter", 0)
    set_value("running", True)
    set_value("time", 0)
    set_value("orders", [])
    set_value("pending_orders", [])
    set_value("grid_map", build_grid_map())


class SystemManager:
    """Manages funds, the rider roster, the simulation clock, and state."""

    def __init__(self):
        """Ensure the global state is initialised."""
        if get_value("config") is None:
            init_system()

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def config(self):
        """System parameter dictionary."""
        return get_value("config")

    @property
    def funds(self):
        """Current system fund balance (may be negative)."""
        return get_value("funds")

    @funds.setter
    def funds(self, value):
        set_value("funds", int(value))

    @property
    def riders(self):
        """The live list of Rider objects."""
        return get_value("riders")

    @property
    def time(self):
        """Current simulation tick."""
        return get_value("time")

    @property
    def running(self):
        """Whether the main loop should keep running."""
        return bool(get_value("running"))

    def stop(self):
        """Request the main loop to terminate."""
        set_value("running", False)

    # ------------------------------------------------------------------
    # Rider management (CRUD)
    # ------------------------------------------------------------------
    def get_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def should_recruit(self):
        """Decide whether a new rider should be recruited.

        A recruit is made when no rider is idle, the roster is below its
        maximum size, and the system can afford the recruitment cost.
        """
        if len(self.riders) >= self.config["max_riders"]:
            return False
        if any(not rider.orders for rider in self.riders):
            return False
        return self.funds >= self.config["recruit_cost"]

    def recruit_rider(self):
        """Create a new rider, charge the recruitment cost, and register it.

        Returns:
            Rider: The newly recruited rider.
        """
        new_id = (get_value("rider_id_counter") or 0) + 1
        set_value("rider_id_counter", new_id)
        self.funds = self.funds - self.config["recruit_cost"]
        rider = Rider(new_id)
        self.riders.append(rider)
        logger.info("recruited rider #%d (funds now %d)", new_id, self.funds)
        return rider

    def remove_rider(self, rider_id):
        """Remove an idle rider from the roster.

        Returns:
            bool: True if the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders:
            return False
        self.riders.remove(rider)
        return True

    # ------------------------------------------------------------------
    # Simulation clock
    # ------------------------------------------------------------------
    def tick(self):
        """Advance the simulation by one tick and move every rider."""
        set_value("time", (get_value("time") or 0) + 1)
        for rider in list(self.riders):
            rider.move()

    # ------------------------------------------------------------------
    # Consistency and recovery
    # ------------------------------------------------------------------
    def check_consistency(self):
        """Return a list of human-readable consistency problems."""
        problems = []
        seen = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                problems.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            if not rider.orders and rider.state != STATE_IDLE:
                problems.append(
                    f"rider #{rider.rider_id} is {rider.state_name} "
                    "without orders")
            for order in rider.orders:
                if order.status == STATUS_COMPLETED:
                    problems.append(
                        f"rider #{rider.rider_id} holds completed "
                        f"order #{order.id}")
                elif order.rider_id != rider.rider_id:
                    problems.append(
                        f"order #{order.id} is not bound to rider "
                        f"#{rider.rider_id}")
        if not isinstance(self.funds, int):
            problems.append("system funds is not an integer")
        return problems

    def repair(self):
        """Attempt to restore a consistent state.

        Removes invalid orders from rider queues and resets affected riders
        to idle so that they re-plan on their next tick.

        Returns:
            int: Number of riders that were repaired.
        """
        repaired = 0
        for rider in self.riders:
            valid = [order for order in rider.orders
                     if order.status != STATUS_COMPLETED
                     and order.rider_id == rider.rider_id]
            if len(valid) != len(rider.orders) or (
                    not valid and rider.state != STATE_IDLE):
                rider.orders = valid
                rider.reset_to_idle()
                repaired += 1
        if repaired:
            logger.warning("repaired %d rider(s)", repaired)
        return repaired

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def load_config(self, path):
        """Load system parameters from a JSON file.

        Args:
            path: Path to a JSON object. Known keys are those of
                DEFAULT_CONFIG plus an optional "funds" value.

        Returns:
            dict: A copy of the updated configuration.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the content is malformed.
        """
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration file must contain a JSON object")
        config = self.config
        for key, value in data.items():
            if key == "funds":
                if isinstance(value, bool) or not isinstance(value, int):
                    raise ValueError("'funds' must be an integer")
                self.funds = value
                continue
            if key not in DEFAULT_CONFIG:
                logger.warning("ignoring unknown config key %r", key)
                continue
            if (isinstance(value, bool) or not isinstance(value, int)
                    or value < 0):
                raise ValueError(f"'{key}' must be a non-negative integer")
            config[key] = value
        logger.info("configuration loaded from %s", path)
        return dict(config)

    def save_state(self, path):
        """Write riders, orders, funds, and parameters to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "time": self.time,
            "funds": self.funds,
            "config": self.config,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict()
                       for order in get_value("orders") or []],
            "pending_order_ids": [order.id for order in
                                  get_value("pending_orders") or []],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("state saved to %s", path)
