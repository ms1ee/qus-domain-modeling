"""System-level orchestration: funds, rider recruitment, and the tick loop."""

import json
import logging

import globalvar
from order import OrderManager
from rider import Rider

logger = logging.getLogger("dispatch.system")

DEFAULT_CONFIG = {
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "order_base_fee": 50,
    "fee_per_cell": 10,
    "rider_speed": 50,
}


def init_system():
    """Initialise global variables and default configuration.

    Resets riders, orders, funds, the tick counter and the running flag.
    """
    globalvar._init()
    globalvar.set_value("config", dict(DEFAULT_CONFIG))


class SystemManager:
    """Manages funds, riders, orders and the simulation clock."""

    def __init__(self, config_path=None):
        """Initialise the system and optionally load a JSON configuration.

        Args:
            config_path: Optional path to a JSON configuration file.
        """
        init_system()
        self.order_manager = OrderManager()
        self.last_recruited = 0
        if config_path:
            self.load_config(config_path)

    # ----- funds and configuration -------------------------------------
    @property
    def funds(self):
        """Current system fund balance (may be negative)."""
        return globalvar.get_value("funds", 0)

    def add_funds(self, amount):
        """Add (or subtract, if negative) funds.

        Args:
            amount: Integer amount to add.
        """
        globalvar.set_value("funds", self.funds + int(amount))

    @property
    def config(self):
        """The active configuration dictionary."""
        return globalvar.get_value("config")

    def load_config(self, path):
        """Load system parameters from a JSON file.

        Args:
            path: Path to the JSON configuration file.

        Returns:
            True if the file was loaded, False otherwise.
        """
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
        except FileNotFoundError:
            logger.warning("Config file %s not found; using defaults.", path)
            return False
        except (OSError, json.JSONDecodeError) as exc:
            logger.error("Failed to load config %s: %s", path, exc)
            return False
        if not isinstance(data, dict):
            logger.error("Config file %s must contain a JSON object.", path)
            return False
        for key in DEFAULT_CONFIG:
            value = data.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                self.config[key] = value
        return True

    # ----- rider management --------------------------------------------
    @property
    def riders(self):
        """The dynamic list of Rider objects."""
        return globalvar.get_value("riders")

    def create_rider(self):
        """Create a new idle rider with an auto-incremented ID.

        Returns:
            The created Rider.
        """
        rider_id = globalvar.next_id("rider_id_counter")
        rider = Rider(rider_id, speed=self.config["rider_speed"])
        self.riders.append(rider)
        logger.info("Recruited rider #%d", rider_id)
        return rider

    def find_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id):
        """Remove an idle rider from the system.

        Args:
            rider_id: ID of the rider to remove.

        Returns:
            True if removed.

        Raises:
            ValueError: If the rider does not exist or still has orders.
        """
        rider = self.find_rider(rider_id)
        if rider is None:
            raise ValueError(f"Rider #{rider_id} does not exist.")
        if rider.orders:
            raise ValueError(f"Rider #{rider_id} still has active orders.")
        self.riders.remove(rider)
        return True

    def check_recruitment(self):
        """Recruit riders while funds are at or above the threshold.

        Each recruit costs ``recruit_cost`` from funds.

        Returns:
            Number of riders recruited.
        """
        threshold = self.config["recruit_threshold"]
        cost = self.config["recruit_cost"]
        created = 0
        while self.funds >= threshold:
            if cost > 0:
                self.add_funds(-cost)
            self.create_rider()
            created += 1
            if cost <= 0:
                break
        return created

    # ----- orders and simulation ---------------------------------------
    def submit_order(self, res_pos, cus_pos):
        """Create an order, credit its fee, recruit riders and assign.

        Args:
            res_pos: Restaurant raw coordinates ``[x, y]``.
            cus_pos: Customer raw coordinates ``[x, y]``.

        Returns:
            The created Order. ``self.last_recruited`` holds the number of
            riders recruited while processing this order.
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        self.add_funds(self.order_manager.fee_for(order))
        self.last_recruited = self.check_recruitment()
        self.order_manager.assign_pending()
        return order

    def tick(self):
        """Advance the simulation by one time unit.

        Increments the clock, moves every rider, assigns queued orders and
        checks recruitment.
        """
        globalvar.set_value("tick", globalvar.get_value("tick", 0) + 1)
        for rider in list(self.riders):
            rider.move()
        self.order_manager.assign_pending()
        self.check_recruitment()

    @property
    def is_running(self):
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("running", True))

    def stop(self):
        """Signal the main loop to exit."""
        globalvar.set_value("running", False)

    def snapshot(self):
        """Return a dictionary describing the current system state."""
        return {
            "tick": globalvar.get_value("tick", 0),
            "funds": self.funds,
            "pending_orders": len(globalvar.get_value("pending_orders", [])),
            "riders": [rider.to_dict() for rider in self.riders],
        }

    def save_state(self, path):
        """Persist configuration, riders and order history as JSON.

        Args:
            path: Destination file path.

        Returns:
            True on success, False on I/O failure.
        """
        data = {
            "config": self.config,
            "funds": self.funds,
            "tick": globalvar.get_value("tick", 0),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": self.order_manager.order_records(),
        }
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
        except OSError as exc:
            logger.error("Failed to save state to %s: %s", path, exc)
            return False
        return True
