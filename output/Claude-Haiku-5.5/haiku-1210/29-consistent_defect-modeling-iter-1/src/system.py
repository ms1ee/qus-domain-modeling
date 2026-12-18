"""System manager: funds, rider recruitment, ticking and persistence."""

import json
import logging
import os

import globalvar
from grid_map import GridMap
from order import OrderManager
from order_model import STATUS_ASSIGNED, STATUS_COMPLETED, STATUS_PENDING, STATUS_PICKED_UP
from rider import Rider, STATE_IDLE

logger = logging.getLogger(__name__)

CONFIG_FILE = "config.json"
STATE_FILE = "dispatch_state.json"

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
    "max_route_ticks": 500,
}


def load_config(path=CONFIG_FILE):
    """Load system parameter overrides from a JSON configuration file.

    The file may either be a flat object or contain a ``"parameters"``
    object. Unknown keys are ignored. A missing or invalid file yields no
    overrides.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Dictionary of recognised parameter overrides.
    """
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        return {}
    params = data.get("parameters", data)
    if not isinstance(params, dict):
        return {}
    return {key: value for key, value in params.items()
            if key in DEFAULT_CONFIG and isinstance(value, int)}


class SystemManager:
    """Core coordinator for funds, riders, orders and simulated time."""

    def __init__(self, config=None):
        """Create the system with default or overridden parameters.

        Args:
            config: Optional dictionary overriding entries of DEFAULT_CONFIG.
        """
        self.config = dict(DEFAULT_CONFIG)
        self.config.update(config or {})
        self.funds = int(self.config["initial_funds"])
        self.rider_id_counter = 0
        self.is_running = True
        self.current_time = 0
        self.grid_map = GridMap()
        self.order_manager = OrderManager()
        self.riders = []
        self._sync_globals()

    def _sync_globals(self):
        """Mirror core state into the global variable store."""
        globalvar.set_value("funds", self.funds)
        globalvar.set_value("rider_id_counter", self.rider_id_counter)
        globalvar.set_value("is_running", self.is_running)
        globalvar.set_value("current_time", self.current_time)
        globalvar.set_value("riders", self.riders)

    def find_rider(self, rider_id):
        """Return the rider with ``rider_id`` or ``None``."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_rider_count(self):
        """Return the number of riders without active orders."""
        return sum(1 for rider in self.riders if rider.is_idle())

    def recruit_rider(self):
        """Create a new rider at (400, 400) and deduct the recruitment cost.

        Returns:
            The newly created :class:`Rider`.
        """
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        self.funds -= int(self.config["recruit_cost"])
        self._sync_globals()
        logger.info("Recruited rider %d", rider.rider_id)
        return rider

    def _recruit_if_needed(self):
        """Recruit one rider when funds allow and pending orders exceed idle riders.

        Returns:
            The new rider, or ``None`` if no recruitment happened.
        """
        pending = self.order_manager.pending_count()
        if self.funds >= int(self.config["recruit_threshold"]) \
                and pending > self.idle_rider_count():
            return self.recruit_rider()
        return None

    def submit_order(self, restaurant_pos, customer_pos):
        """Create an order, possibly recruit a rider, and dispatch it.

        Args:
            restaurant_pos: ``[x, y]`` of the restaurant.
            customer_pos: ``[x, y]`` of the customer.

        Returns:
            Tuple ``(order, new_rider_or_None)``.
        """
        order = self.order_manager.create_order(restaurant_pos, customer_pos)
        new_rider = self._recruit_if_needed()
        self.order_manager.assign_pending()
        self._sync_globals()
        return order, new_rider

    def check_consistency(self):
        """Repair inconsistent order/rider state.

        Orders pointing at unknown riders are returned to the pending queue,
        and every rider's state is re-derived from its order list.
        """
        rider_ids = {rider.rider_id for rider in self.riders}
        for order in self.order_manager.orders:
            if order.status in (STATUS_ASSIGNED, STATUS_PICKED_UP) \
                    and order.rider_id not in rider_ids:
                logger.warning("Order %d lost its rider; re-queueing", order.id)
                order.status = STATUS_PENDING
                order.rider_id = None
                if order not in self.order_manager.pending:
                    self.order_manager.pending.append(order)
        for rider in self.riders:
            rider.sync_state()

    def recover(self):
        """Recover from an unexpected failure during a tick."""
        try:
            self.check_consistency()
            self.order_manager.assign_pending()
        except Exception:  # pragma: no cover - last-resort safety net
            logger.exception("Recovery attempt failed")
        self._sync_globals()

    def tick(self):
        """Advance the simulation by one unit of time.

        Order of operations: advance clock, recruit if needed, dispatch
        pending orders, move every rider, then verify consistency.
        """
        self.current_time += 1
        self._sync_globals()
        try:
            self._recruit_if_needed()
            self.order_manager.assign_pending()
            for rider in list(self.riders):
                rider.move()
            self.check_consistency()
        except Exception:
            logger.exception("Tick %d failed; recovering state", self.current_time)
            self.recover()
        self._sync_globals()

    def simulate_until_delivered(self, order, max_ticks=None):
        """Run ticks until ``order`` is completed or a tick limit is reached.

        Args:
            order: The order to follow.
            max_ticks: Optional tick limit (defaults to configuration).

        Returns:
            Dictionary with keys ``delivered`` (bool), ``ticks`` (int),
            ``route`` (list of ``(x, y)`` points) and ``rider_id``.
        """
        limit = max_ticks or int(self.config["max_route_ticks"])
        route = []
        rider = None
        ticks = 0
        while order.status != STATUS_COMPLETED and ticks < limit:
            self.tick()
            ticks += 1
            if rider is None and order.rider_id is not None:
                rider = self.find_rider(order.rider_id)
                if rider is not None:
                    route.append(rider.position)
            if rider is not None and route[-1] != rider.position:
                route.append(rider.position)
        return {
            "delivered": order.status == STATUS_COMPLETED,
            "ticks": ticks,
            "route": route,
            "rider_id": order.rider_id,
        }

    def completed_order_count(self):
        """Return the number of completed orders."""
        return sum(1 for order in self.order_manager.orders
                   if order.status == STATUS_COMPLETED)

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "config": dict(self.config),
            "funds": self.funds,
            "current_time": self.current_time,
            "rider_id_counter": self.rider_id_counter,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }

    def save_state(self, path=STATE_FILE):
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("State saved to %s", path)


def init_system():
    """Initialise global state and create the system manager.

    Parameters are loaded from ``config.json`` in the working directory if
    present; otherwise defaults are used.

    Returns:
        The initialised :class:`SystemManager`.
    """
    globalvar._init()
    system = SystemManager(load_config())
    globalvar.set_value("system", system)
    return system
