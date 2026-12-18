"""System initialisation, funds, rider recruitment and simulation clock."""

import json
import logging

import globalvar
from order import OrderManager
from order_model import STATUS_COMPLETED, STATUS_PENDING
from rider import STATE_NAMES, Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "order_fee": 100,
    "late_ticks": 1000,
    "late_penalty": 20,
    "rider_speed": 1,
    "max_ticks_per_order": 5000,
    "initial_funds": 0,
}


def load_config(path):
    """Load system parameters from a JSON file.

    Returns:
        Dictionary of overrides. Missing or malformed files produce a warning
        and an empty dictionary so the defaults remain in effect.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not load config %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.warning("Config %s must contain a JSON object", path)
        return {}
    return data


class SystemManager:
    """Owns funds, riders, orders and the simulation clock."""

    def __init__(self, config=None):
        """Build the manager with defaults overridden by ``config``.

        Args:
            config: Optional dictionary of parameter overrides.
        """
        self.config = dict(DEFAULT_CONFIG)
        for key, value in (config or {}).items():
            if key in DEFAULT_CONFIG:
                self.config[key] = value
        self.config["recruit_cost"] = max(1, int(self.config["recruit_cost"]))
        globalvar.set_value("config", self.config)
        globalvar.set_value("funds", int(self.config["initial_funds"]))
        self.orders = OrderManager(late_ticks=self.config["late_ticks"])

    @property
    def riders(self):
        """The live list of riders."""
        return globalvar.get_value("riders", [])

    @property
    def funds(self):
        """Current system fund balance."""
        return globalvar.get_value("funds", 0)

    @property
    def current_tick(self):
        """Current simulated tick."""
        return globalvar.get_value("tick", 0)

    def adjust_funds(self, amount):
        """Add ``amount`` (may be negative) to the fund balance.

        Returns:
            The new fund balance.
        """
        new_value = self.funds + int(amount)
        globalvar.set_value("funds", new_value)
        return new_value

    def spawn_rider(self):
        """Create a new idle rider with the next unique id."""
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter, speed=int(self.config["rider_speed"]))
        self.riders.append(rider)
        logger.info("Recruited rider #%d", counter)
        return rider

    def check_recruitment(self):
        """Recruit riders while funds are at or above the threshold.

        Each recruit costs ``recruit_cost`` from the fund balance.

        Returns:
            List of newly created riders.
        """
        new_riders = []
        while self.funds >= int(self.config["recruit_threshold"]):
            self.adjust_funds(-self.config["recruit_cost"])
            new_riders.append(self.spawn_rider())
        return new_riders

    def place_order(self, restaurant, customer):
        """Create an order, collect its fee, recruit and assign.

        Args:
            restaurant: ``(x, y)`` restaurant coordinate.
            customer: ``(x, y)`` customer coordinate.

        Returns:
            Tuple ``(order, new_riders, rider)`` where ``rider`` is the rider
            the order was assigned to, or None if it is still queued.
        """
        order = self.orders.create_order(
            restaurant[0], restaurant[1], customer[0], customer[1]
        )
        self.adjust_funds(self.config["order_fee"])
        new_riders = self.check_recruitment()
        self.orders.retry_pending()
        rider = None
        if order.rider_id is not None:
            rider = self._rider_by_id(order.rider_id)
        return order, new_riders, rider

    def tick(self):
        """Advance the simulation by one tick.

        Order: retry pending assignments, move every rider, then settle any
        newly completed orders (applying late penalties).
        """
        globalvar.set_value("tick", self.current_tick + 1)
        self.orders.retry_pending()
        for rider in list(self.riders):
            rider.move()
        for order in self.orders.settle_completed():
            if order.late:
                self.adjust_funds(-self.config["late_penalty"])
                logger.info("Order #%d was late", order.id)

    def run_until_completed(self, order, max_ticks=None):
        """Run ticks until ``order`` is delivered or the tick limit is hit.

        Args:
            order: The order to follow.
            max_ticks: Optional tick limit (defaults to configuration).

        Returns:
            Dictionary with keys ``completed``, ``ticks``, ``path`` (list of
            ``(x, y)`` positions of the assigned rider), ``rider_id`` and
            ``speed``.
        """
        limit = int(max_ticks or self.config["max_ticks_per_order"])
        rider = None
        if order.rider_id is not None:
            rider = self._rider_by_id(order.rider_id)
        path = []
        if rider is not None:
            path.append(rider.position)
        ticks = 0
        if order.status == STATUS_PENDING and not self.riders:
            return self._run_result(order, ticks, path, rider)
        while order.status != STATUS_COMPLETED and ticks < limit:
            self.tick()
            ticks += 1
            if rider is None and order.rider_id is not None:
                rider = self._rider_by_id(order.rider_id)
            if rider is not None and (not path or path[-1] != rider.position):
                path.append(rider.position)
        return self._run_result(order, ticks, path, rider)

    @staticmethod
    def _run_result(order, ticks, path, rider):
        """Build the dictionary returned by run_until_completed."""
        return {
            "completed": order.status == STATUS_COMPLETED,
            "ticks": ticks,
            "path": path,
            "rider_id": order.rider_id,
            "speed": rider.speed if rider is not None else None,
        }

    def _rider_by_id(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def snapshot(self):
        """Return a dictionary describing the current system state."""
        return {
            "tick": self.current_tick,
            "funds": self.funds,
            "rider_count": len(self.riders),
            "pending_orders": len(self.orders.pending_orders()),
            "riders": [
                {
                    "rider_id": rider.rider_id,
                    "x": rider.x,
                    "y": rider.y,
                    "speed": rider.speed,
                    "state": rider.state,
                    "state_name": STATE_NAMES.get(rider.state, "unknown"),
                    "orders": [
                        {"id": order.id, "status": order.status}
                        for order in rider.orders
                    ],
                }
                for rider in self.riders
            ],
        }

    def save_state(self, path):
        """Persist configuration, riders and order history as JSON.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "tick": self.current_tick,
            "funds": self.funds,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "config": self.config,
            "riders": [
                {
                    "rider_id": rider.rider_id,
                    "x": rider.x,
                    "y": rider.y,
                    "speed": rider.speed,
                    "state": rider.state,
                    "special_case": rider.special_case,
                    "orders": [order.id for order in rider.orders],
                }
                for rider in self.riders
            ],
            "orders": [order.to_dict() for order in self.orders.all_orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)


def init_system(config=None):
    """Reset global state and create a ready-to-use SystemManager.

    Args:
        config: Optional dictionary of parameter overrides.

    Returns:
        A fully initialised SystemManager.
    """
    globalvar._init()
    return SystemManager(config)
