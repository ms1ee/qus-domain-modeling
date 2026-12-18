"""System manager: funds, rider lifecycle, simulation clock and state."""

import logging

import globalvar
from config import MAP_SIZE, load_config, write_json
from order_model import Order
from rider import STATE_IDLE, STATE_NAMES, Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Owns system funds, the rider list and the simulated clock."""

    def __init__(self, config):
        """Create the manager.

        Args:
            config: Dictionary of system parameters.
        """
        self.config = config

    @property
    def riders(self):
        """The list of Rider objects currently on duty."""
        return globalvar.get_value("riders")

    @property
    def funds(self):
        """Current system funds (integer, may be negative)."""
        return globalvar.get_value("funds", 0)

    @property
    def tick_count(self):
        """Current simulated tick."""
        return int(globalvar.get_value("tick", 0) or 0)

    @property
    def running(self):
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", True))

    @running.setter
    def running(self, value):
        globalvar.set_value("running", bool(value))

    def add_funds(self, amount):
        """Adjust system funds by ``amount`` (can be negative).

        Args:
            amount: Integer amount to add.
        """
        globalvar.set_value("funds", int(self.funds) + int(amount))

    def _next_rider_id(self):
        """Increment and return the rider ID counter."""
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        return counter

    def create_rider(self):
        """Create a new idle rider and add it to the rider list.

        Returns:
            The newly created Rider.

        Raises:
            RuntimeError: If the maximum number of riders is reached.
        """
        if len(self.riders) >= int(self.config["max_riders"]):
            raise RuntimeError("maximum number of riders reached")
        rider = Rider(self._next_rider_id())
        self.riders.append(rider)
        logger.info("Rider #%d recruited.", rider.rider_id)
        return rider

    def try_recruit(self):
        """Recruit riders while funds are at or above the threshold.

        Each recruit costs ``recruit_cost`` from the funds.

        Returns:
            List of newly created riders (empty if none were recruited).
        """
        created = []
        threshold = int(self.config["recruit_threshold"])
        cost = int(self.config["recruit_cost"])
        limit = int(self.config["max_riders"])
        while self.funds >= threshold and len(self.riders) < limit:
            self.add_funds(-cost)
            created.append(self.create_rider())
        return created

    def get_rider(self, rider_id):
        """Return the rider with the given ID, or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id):
        """Remove an idle rider with no orders from the rider list.

        Args:
            rider_id: ID of the rider to remove.

        Returns:
            True if the rider was removed, False otherwise.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders:
            return False
        self.riders.remove(rider)
        logger.info("Rider #%d removed.", rider_id)
        return True

    def tick(self):
        """Advance the whole simulation by one tick.

        Each rider is moved. Errors in a single rider are logged and that
        rider is reset to a safe state so the rest of the system continues.
        Completed deliveries are settled financially.

        Returns:
            List of ``(tick, rider_id, event, order_id)`` report tuples.
        """
        current = self.tick_count + 1
        globalvar.set_value("tick", current)
        report = []
        for rider in list(self.riders):
            try:
                events = rider.move()
            except Exception:  # pylint: disable=broad-except
                logger.exception("Rider #%d failed at tick %d; resetting.",
                                 rider.rider_id, current)
                rider.state = STATE_IDLE
                rider.route = []
                rider.special_case = False
                events = []
            for event, order in events:
                order_id = order.id if order is not None else None
                report.append((current, rider.rider_id, event, order_id))
                if event == "delivered_to_customer" and order is not None:
                    self._settle(order)
        return report

    def _settle(self, order):
        """Credit the order fee and debit fuel cost, then recruit if able.

        Args:
            order: The completed Order.
        """
        fee = int(self.config["order_fee"])
        fuel = order.travel_distance // int(self.config["fuel_units_per_cost"])
        self.add_funds(fee - fuel)
        self.try_recruit()

    def check_consistency(self):
        """Check internal state for inconsistencies.

        Returns:
            List of human-readable issue descriptions (empty when healthy).
        """
        issues = []
        seen = set()
        if not isinstance(self.funds, int):
            issues.append("system funds are not an integer")
        for rider in self.riders:
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            if not (0 <= rider.x <= MAP_SIZE and 0 <= rider.y <= MAP_SIZE):
                issues.append(f"rider #{rider.rider_id} is off the map")
            if rider.state == STATE_IDLE and rider.route:
                issues.append(f"rider #{rider.rider_id} is idle with a route")
            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(
                    f"rider #{rider.rider_id} is "
                    f"{STATE_NAMES.get(rider.state, rider.state)} "
                    "without an order")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order #{order.id} is queued on rider "
                        f"#{rider.rider_id} but records rider "
                        f"#{order.rider_id}")
                if order.status in (Order.STATUS_COMPLETED,
                                    Order.STATUS_CANCELLED):
                    issues.append(
                        f"order #{order.id} is {order.status} but still "
                        f"queued on rider #{rider.rider_id}")
        return issues

    def save_state(self, path):
        """Persist parameters, funds, riders and order history as JSON.

        Args:
            path: Destination JSON file.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "parameters": self.config,
            "tick": self.tick_count,
            "funds": self.funds,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "orders": [o.id for o in r.orders],
                    "log": r.log,
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
        }
        write_json(path, data)
        logger.info("State saved to %s.", path)


def init_system(config_path=None):
    """Initialise global variables, configuration and the starting rider.

    Args:
        config_path: Optional path to the JSON configuration file.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()  # pylint: disable=protected-access
    config = load_config(config_path)
    globalvar.set_value("config", config)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("funds", int(config["initial_funds"]))
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    system = SystemManager(config)
    system.try_recruit()
    return system
