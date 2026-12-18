"""System management: funds, rider lifecycle, ticks, persistence."""

import json
import logging

import globalvar
from order import OrderManager
from rider import Rider, STATE_IDLE

logger = logging.getLogger("dispatch.system")


def init_system():
    """Initialize all core parameters on system startup.

    Resets the global variables: empty rider list, rider ID counter at 0,
    running state True, default configuration and simulated time 0.
    """
    globalvar._init()
    logger.info("System initialized with funds=%s", globalvar.get_value("funds"))


class SystemManager:
    """Facade over the global system state (funds, riders, time)."""

    def __init__(self):
        """Create a manager bound to the global state."""
        self.orders = OrderManager()

    @property
    def config(self):
        """The active configuration dictionary."""
        return globalvar.get_value("config")

    @property
    def funds(self):
        """Current system funds (integer, may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    def add_funds(self, amount):
        """Add ``amount`` (may be negative) to the system funds.

        Returns:
            The new fund balance.
        """
        self.funds = self.funds + int(amount)
        return self.funds

    @property
    def riders(self):
        """The dynamic list of riders."""
        return globalvar.get_value("riders")

    @property
    def tick(self):
        """Current simulated time."""
        return int(globalvar.get_value("tick", 0))

    @property
    def is_running(self):
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("is_running", True))

    def stop(self):
        """Signal the main loop to terminate."""
        globalvar.set_value("is_running", False)
        logger.info("System stop requested")

    def add_rider(self):
        """Create a new idle rider with an auto-incremented ID.

        Returns:
            The created Rider.
        """
        new_id = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", new_id)
        rider = Rider(new_id)
        self.riders.append(rider)
        return rider

    def get_rider(self, rider_id):
        """Return the rider with the given ID, or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id):
        """Remove an idle rider that has no assigned orders.

        Returns:
            True if the rider was removed, False otherwise.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.state != STATE_IDLE or rider.orders:
            return False
        self.riders.remove(rider)
        logger.info("Rider #%d removed", rider_id)
        return True

    def recruit_riders(self):
        """Create riders while funds are at or above the recruit threshold.

        Each recruited rider costs ``recruit_cost`` from the funds.

        Returns:
            List of newly created riders (empty if none were recruited).
        """
        threshold = int(self.config["recruit_threshold"])
        cost = int(self.config["recruit_cost"])
        new_riders = []
        while self.funds >= threshold:
            self.add_funds(-cost)
            new_riders.append(self.add_rider())
            logger.info("New rider recruited; funds now %d", self.funds)
        return new_riders

    def advance_tick(self):
        """Advance the simulation by one unit of time.

        Order of operations: increment the clock, move every rider, recruit
        riders if funds allow, then assign queued orders.

        Returns:
            The new simulated time.
        """
        globalvar.set_value("tick", self.tick + 1)
        for rider in list(self.riders):
            rider.move()
        self.recruit_riders()
        self.orders.assign_pending()
        return self.tick

    def check_consistency(self):
        """Check the internal state for inconsistencies.

        Returns:
            List of human-readable problem descriptions (empty if healthy).
        """
        problems = []
        seen_ids = set()
        map_size = int(self.config["map_size"])
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                problems.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if not (0 <= rider.x <= map_size and 0 <= rider.y <= map_size):
                problems.append(f"rider #{rider.rider_id} out of map bounds")
            if rider.state == STATE_IDLE and rider.current_order is not None:
                problems.append(f"rider #{rider.rider_id} idle but has current order")
            if rider.state != STATE_IDLE and rider.current_order is None:
                problems.append(f"rider #{rider.rider_id} busy without current order")
            for order in rider.orders:
                if order.status == "completed":
                    problems.append(
                        f"rider #{rider.rider_id} holds completed order #{order.id}"
                    )
        return problems

    def save_state(self, path):
        """Save parameters, riders and order history to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            True on success, False if the file could not be written.
        """
        data = {
            "config": self.config,
            "funds": self.funds,
            "tick": self.tick,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "order_ids": [o.id for o in r.orders],
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
            "pending_order_ids": [
                o.id for o in globalvar.get_value("pending_orders", [])
            ],
        }
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
        except OSError as exc:
            logger.error("Could not save state to %s: %s", path, exc)
            return False
        logger.info("State saved to %s", path)
        return True

    def load_config(self, path):
        """Load system parameters from a JSON configuration file.

        Only known integer parameters are accepted; anything else is ignored
        with a warning. The file may either be the parameter mapping itself
        or contain it under a ``"config"`` key.

        Args:
            path: Path to the JSON configuration file.

        Returns:
            True if the file was read and applied, False otherwise.
        """
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError) as exc:
            logger.error("Could not load config %s: %s", path, exc)
            return False
        if not isinstance(data, dict):
            logger.error("Config file %s must contain a JSON object", path)
            return False
        params = data.get("config", data)
        if not isinstance(params, dict):
            logger.error("Config section in %s must be a JSON object", path)
            return False
        cfg = self.config
        for key, value in params.items():
            if key not in globalvar.DEFAULT_CONFIG:
                logger.warning("Ignoring unknown config key '%s'", key)
                continue
            if isinstance(value, bool) or not isinstance(value, int):
                logger.warning("Config key '%s' must be an integer; ignored", key)
                continue
            cfg[key] = value
        logger.info("Configuration loaded from %s", path)
        return True
