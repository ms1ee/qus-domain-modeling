"""System manager: funds, rider pool, simulation clock, and persistence."""

import json
import logging

import config
import globalvar
from grid_map import GridMap
from order import OrderManager
from rider import Rider, STATE_IDLE, STATE_PICKING_UP

logger = logging.getLogger(__name__)


class SystemManager:
    """Owns funds, riders, orders, and the simulation clock.

    Scalar state (funds, running_state, rider_id_counter, simulated_time) is
    stored in :mod:`globalvar` so that other modules can access it consistently.
    """

    def __init__(self):
        """Initialize default system state."""
        globalvar.set_value("riders", [])
        self.funds = config.PARAMS["initial_funds"]
        self.running_state = True
        self.rider_id_counter = 0
        self.simulated_time = 0
        self.order_manager = OrderManager()
        self.grid_map = GridMap()

    @property
    def funds(self):
        """System fund balance (integer, may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def running_state(self):
        """Main loop control flag."""
        return bool(globalvar.get_value("running_state", True))

    @running_state.setter
    def running_state(self, value):
        globalvar.set_value("running_state", bool(value))

    @property
    def rider_id_counter(self):
        """Last assigned rider identifier."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value):
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def simulated_time(self):
        """Current simulation tick."""
        return int(globalvar.get_value("simulated_time", 0))

    @simulated_time.setter
    def simulated_time(self, value):
        globalvar.set_value("simulated_time", int(value))

    @property
    def riders(self):
        """The rider list (dynamic array)."""
        return globalvar.get_value("riders", [])

    def add_funds(self, amount):
        """Add ``amount`` (may be negative) to the funds."""
        self.funds = self.funds + int(amount)

    def get_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def create_rider(self):
        """Create and register a new idle rider with an auto-incremented ID."""
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Recruited rider #%d", rider.rider_id)
        return rider

    def check_recruitment(self):
        """Recruit riders while funds are at or above the recruitment threshold.

        Each recruitment consumes ``rider_cost`` from the funds.

        Returns:
            List of newly created riders (possibly empty).
        """
        new_riders = []
        threshold = config.PARAMS["recruit_threshold"]
        cost = config.PARAMS["rider_cost"]
        while self.funds >= threshold:
            self.funds = self.funds - cost
            new_riders.append(self.create_rider())
        return new_riders

    def remove_rider(self, rider_id):
        """Remove an idle rider with no assigned orders.

        Args:
            rider_id: Identifier of the rider.

        Raises:
            ValueError: If the rider does not exist or still has orders.
        """
        rider = self.get_rider(rider_id)
        if rider is None:
            raise ValueError(f"rider #{rider_id} does not exist")
        if rider.orders:
            raise ValueError(f"rider #{rider_id} still has active orders")
        self.riders.remove(rider)
        logger.info("Removed rider #%d", rider_id)

    def place_order(self, res_pos, cus_pos):
        """Create an order, collect its fee, recruit if needed, and assign it.

        Args:
            res_pos: ``(x, y)`` restaurant location.
            cus_pos: ``(x, y)`` customer location.

        Returns:
            Tuple ``(order, rider, new_riders)``; ``rider`` is None if the order
            is queued, ``new_riders`` lists riders recruited by this order.
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        self.add_funds(config.PARAMS["order_fee"])
        new_riders = self.check_recruitment()
        rider = self.order_manager.assign(order)
        return order, rider, new_riders

    def tick(self):
        """Advance the simulation by one tick.

        Order: validate state, recruit riders, assign pending orders, then move
        every rider. Exceptions in a single rider are logged and recovered so the
        simulation keeps running.
        """
        if not self.running_state:
            return
        self.simulated_time = self.simulated_time + 1
        self.validate_state()
        self.check_recruitment()
        try:
            self.order_manager.retry_pending()
        except Exception:  # noqa: BLE001 - keep the simulation alive
            logger.exception("Failed to retry pending orders")
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - error recovery
                logger.exception("Rider #%s failed during tick; recovering",
                                 rider.rider_id)
                self._recover_rider(rider)
        logger.debug("Tick %d complete", self.simulated_time)

    def validate_state(self):
        """Check and repair state consistency between riders and orders.

        Returns:
            List of human-readable issue descriptions that were repaired.
        """
        issues = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)
            if not rider.orders:
                if rider.state != STATE_IDLE:
                    issues.append(f"rider #{rider.rider_id} had no orders but was not idle")
                    rider.state = STATE_IDLE
                if rider.route:
                    rider.route = []
            elif rider.state == STATE_IDLE:
                issues.append(f"rider #{rider.rider_id} had orders while idle")
                rider.begin_pickup()
        if issues:
            logger.warning("State repaired: %s", "; ".join(issues))
        return issues

    def save_state(self, path):
        """Write parameters, riders, and order history to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "parameters": dict(config.PARAMS),
            "system": {
                "funds": self.funds,
                "simulated_time": self.simulated_time,
                "rider_id_counter": self.rider_id_counter,
            },
            "riders": [self._rider_to_dict(r) for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)

    def shutdown(self):
        """Stop the main loop."""
        self.running_state = False
        logger.info("System shutdown requested")

    def _recover_rider(self, rider):
        """Reset a rider's transient movement data after an exception."""
        rider.route = []
        rider.wait_ticks = 0
        if not rider.orders:
            rider.state = STATE_IDLE
        elif rider.state == STATE_IDLE:
            rider.state = STATE_PICKING_UP

    @staticmethod
    def _rider_to_dict(rider):
        """Serialize a rider to a JSON-compatible dictionary."""
        return {
            "rider_id": rider.rider_id,
            "x": rider.x,
            "y": rider.y,
            "speed": rider.speed,
            "state": rider.state,
            "special_case": rider.special_case,
            "total_distance": rider.total_distance,
            "order_ids": [o.id for o in rider.orders],
            "log": list(rider.log),
        }


def init_system():
    """Initialize global state and create the system manager.

    Resets the global variable store, creates the :class:`SystemManager`, and
    performs the initial rider recruitment check.

    Returns:
        The initialized :class:`SystemManager`.
    """
    globalvar._init()
    manager = SystemManager()
    globalvar.set_value("system", manager)
    new_riders = manager.check_recruitment()
    logger.info("System initialized; %d initial rider(s) recruited", len(new_riders))
    return manager
