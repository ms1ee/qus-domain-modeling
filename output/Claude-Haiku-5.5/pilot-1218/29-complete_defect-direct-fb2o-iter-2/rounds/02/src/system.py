"""System management: configuration, funds, rider recruitment, simulation.

The SystemManager owns the simulation clock. Each call to :meth:`tick`
advances time by one unit, moves every rider, settles completed orders
(delivery fee minus fuel cost) and checks whether a new rider should be
recruited because funds reached the recruitment threshold.
"""

import json
import logging
import os

import globalvar
from order import OrderManager
from rider import Rider

logger = logging.getLogger(__name__)

CONFIG_PATH = "config.json"
STATE_PATH = "dispatch_state.json"

DEFAULT_CONFIG = {
    "initial_funds": 300,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "delivery_fee": 100,
    "fuel_cost_per_unit": 0.05,
    "rider_speed": 25,
    "max_ticks_per_order": 5000,
}


def load_config(path=CONFIG_PATH):
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Dictionary of configuration values.
    """
    config = dict(DEFAULT_CONFIG)
    if not os.path.exists(path):
        return config
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s: %s; using defaults.", path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("Config %s is not a JSON object; using defaults.", path)
        return config
    config.update({k: v for k, v in data.items() if k in DEFAULT_CONFIG})
    return config


def init_system(config_path=CONFIG_PATH):
    """Initialise global variables and load configuration.

    Args:
        config_path: Optional path to the configuration file.
    """
    globalvar._init()
    config = load_config(config_path)
    globalvar.set_value("config", config)
    globalvar.set_value("funds", int(config["initial_funds"]))


class SystemManager:
    """Coordinates riders, orders, funds and the simulation clock."""

    def __init__(self):
        """Attach to the global state initialised by :func:`init_system`."""
        self.config = globalvar.get_value("config") or dict(DEFAULT_CONFIG)
        self.order_manager = OrderManager()

    @property
    def funds(self):
        """Current system fund balance (integer)."""
        return int(globalvar.get_value("funds", 0))

    @property
    def riders(self):
        """List of all current riders."""
        return globalvar.get_value("riders", [])

    @property
    def tick_count(self):
        """Current simulated time."""
        return int(globalvar.get_value("tick", 0))

    @property
    def running(self):
        """Main-loop running flag."""
        return bool(globalvar.get_value("running", True))

    def add_funds(self, amount):
        """Adjust the fund balance.

        Args:
            amount: Positive or negative integer change.

        Returns:
            The new balance.
        """
        new_balance = self.funds + int(amount)
        globalvar.set_value("funds", new_balance)
        return new_balance

    def create_rider(self):
        """Create a new idle rider with an auto-incremented ID.

        Returns:
            The created Rider.
        """
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter, speed=int(self.config["rider_speed"]))
        self.riders.append(rider)
        logger.info("Recruited rider #%s", counter)
        return rider

    def find_rider(self, rider_id):
        """Return the rider with the given ID, or None."""
        return next((r for r in self.riders if r.rider_id == rider_id), None)

    def remove_rider(self, rider_id):
        """Remove an idle rider from the system.

        Args:
            rider_id: ID of the rider to remove.

        Returns:
            True when removed.

        Raises:
            KeyError: If the rider does not exist.
            ValueError: If the rider still holds orders.
        """
        rider = self.find_rider(rider_id)
        if rider is None:
            raise KeyError(f"Rider #{rider_id} does not exist.")
        if rider.orders:
            raise ValueError(f"Rider #{rider_id} still has active orders.")
        self.riders.remove(rider)
        logger.info("Removed rider #%s", rider_id)
        return True

    def check_recruitment(self):
        """Recruit riders while funds are at or above the threshold.

        Each recruitment costs ``recruit_cost`` from the fund balance.

        Returns:
            List of newly created riders.
        """
        threshold = int(self.config["recruit_threshold"])
        cost = int(self.config["recruit_cost"])
        created = []
        while self.funds >= threshold:
            self.add_funds(-cost)
            created.append(self.create_rider())
            if cost <= 0:
                break
        return created

    def start_order(self, coords):
        """Create an order, assign a rider, and run until it is delivered.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            Dictionary with keys ``order``, ``rider``, ``new_rider`` (bool),
            ``new_riders`` (list) and ``ticks`` (elapsed simulated time).

        Raises:
            ValueError: For invalid coordinates.
            RuntimeError: If no rider is available or the order times out.
        """
        new_riders = self.check_recruitment()
        if not self.riders:
            raise RuntimeError(
                f"No rider available: funds {self.funds} are below the "
                f"recruitment threshold {self.config['recruit_threshold']}."
            )
        order = self.order_manager.create_order(coords)
        rider = self.order_manager.assign(order)
        if rider is None:
            raise RuntimeError("Order could not be assigned to any rider.")

        limit = int(self.config["max_ticks_per_order"])
        elapsed = 0
        while order.status != "completed":
            if elapsed >= limit:
                raise RuntimeError(
                    f"Order #{order.id} did not complete within {limit} ticks."
                )
            self.tick()
            elapsed += 1

        return {
            "order": order,
            "rider": rider,
            "new_rider": bool(new_riders),
            "new_riders": new_riders,
            "ticks": elapsed,
        }

    def tick(self):
        """Advance the simulation by one unit of time.

        Returns:
            List of orders completed during this tick.
        """
        globalvar.set_value("tick", self.tick_count + 1)
        for rider in list(self.riders):
            rider.move()

        completed = self.order_manager.collect_completed()
        rate = float(self.config["fuel_cost_per_unit"])
        fee = int(self.config["delivery_fee"])
        for order in completed:
            fuel = int(round(order.distance * rate))
            self.add_funds(fee - fuel)
            logger.info("Order #%s settled: fee %s, fuel %s",
                        order.id, fee, fuel)

        self.check_recruitment()
        return completed

    def save_state(self, path=STATE_PATH):
        """Persist configuration, funds, riders and orders as JSON.

        Args:
            path: Destination file path.

        Returns:
            True on success, False if the file could not be written.
        """
        data = {
            "tick": self.tick_count,
            "funds": self.funds,
            "config": self.config,
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "orders": [o.id for o in r.orders],
                    "special_case": r.special_case,
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in OrderManager.all_orders()],
        }
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
        except OSError as exc:
            logger.error("Failed to save state to %s: %s", path, exc)
            return False
        logger.info("State saved to %s", path)
        return True
