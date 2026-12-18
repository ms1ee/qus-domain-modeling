"""System manager: funds, rider recruitment, simulation ticks and persistence.

Funds are stored in the global variable store. A new rider is recruited each
time the funds reach the rider cost (300); the cost is deducted when a rider
is hired. Each completed delivery pays a fixed fee into the funds.
"""

import json
import logging

import globalvar
from globalvar import get_value, set_value
from order import OrderManager
from rider import IDLE, Rider

logger = logging.getLogger("dispatch.system")

CONFIG = {
    "initial_funds": 300,
    "rider_cost": 300,
    "delivery_fee": 100,
    "rider_speed": 10,
    "max_ticks_per_order": 10000,
}


def load_config(path):
    """Load system parameters from a JSON configuration file.

    Only known integer parameters are applied. The file may either be a flat
    object or contain a nested "config" object.

    Args:
        path: Path to the JSON file.

    Returns:
        True if the file was read and applied, False otherwise.
    """
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s: %s", path, exc)
        return False
    if not isinstance(data, dict):
        logger.warning("Config %s must contain a JSON object", path)
        return False
    params = data.get("config") if isinstance(data.get("config"), dict) else data
    for key in CONFIG:
        value = params.get(key)
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            CONFIG[key] = value
    return True


class SystemManager:
    """Core coordinator for funds, riders, orders and simulated time.

    Attributes:
        order_manager (OrderManager): Owns all orders and the pending queue.
    """

    def __init__(self):
        """Create the system manager with a fresh order manager."""
        self.order_manager = OrderManager()

    @property
    def funds(self):
        """Current system funds (integer, may be negative)."""
        return get_value("funds", 0)

    @funds.setter
    def funds(self, value):
        set_value("funds", int(value))

    @property
    def current_tick(self):
        """Current simulated time."""
        return get_value("tick", 0)

    @current_tick.setter
    def current_tick(self, value):
        set_value("tick", int(value))

    @property
    def is_running(self):
        """Whether the main loop should keep running."""
        return get_value("is_running", True)

    @is_running.setter
    def is_running(self, value):
        set_value("is_running", bool(value))

    @property
    def riders(self):
        """List of all riders currently managed by the system."""
        return get_value("riders", [])

    def _next_rider_id(self):
        """Return a new unique rider ID."""
        counter = get_value("rider_id_counter", 0) + 1
        set_value("rider_id_counter", counter)
        return counter

    def add_rider(self):
        """Create a new idle rider and register it.

        Returns:
            The created Rider.
        """
        rider = Rider(self._next_rider_id())
        rider.speed = CONFIG["rider_speed"]
        self.riders.append(rider)
        logger.info("Rider %d recruited", rider.rider_id)
        return rider

    def recruit_if_funded(self):
        """Recruit riders while funds are at or above the rider cost.

        Returns:
            List of newly recruited riders (empty if none).
        """
        new_riders = []
        while self.funds >= CONFIG["rider_cost"]:
            self.funds = self.funds - CONFIG["rider_cost"]
            new_riders.append(self.add_rider())
        return new_riders

    def rider_by_id(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def tick(self):
        """Advance the simulation by one unit of time.

        Order of operations: advance the clock, recruit riders if funded,
        dispatch pending orders, move every rider, pay out completed
        deliveries, and check state consistency.
        """
        self.current_tick = self.current_tick + 1
        self.recruit_if_funded()
        self.order_manager.dispatch_pending()
        for rider in list(self.riders):
            rider.move()
        for _ in self.order_manager.settle_completed():
            self.funds = self.funds + CONFIG["delivery_fee"]
        for issue in self.check_consistency():
            logger.warning("Consistency issue: %s", issue)

    def handle_order(self, res_pos, cus_pos):
        """Create an order, dispatch it and simulate until it is delivered.

        Args:
            res_pos: [restaurant_x, restaurant_y].
            cus_pos: [customer_x, customer_y].

        Returns:
            Dict with keys: order, rider, new_rider (bool), trail, ticks.

        Raises:
            ValueError: If coordinates are invalid.
            RuntimeError: If no rider is available and cannot be recruited,
                or the order cannot be completed within the tick limit.
        """
        recruited = self.recruit_if_funded()
        order = self.order_manager.create_order(res_pos, cus_pos)
        rider = self.order_manager.dispatch(order)
        if rider is None and not self.riders:
            self.order_manager.cancel(order)
            raise RuntimeError(
                f"No rider available and funds {self.funds} are below the "
                f"recruitment cost {CONFIG['rider_cost']}."
            )

        ticks = 0
        while order.status != "completed":
            if ticks >= CONFIG["max_ticks_per_order"]:
                self.order_manager.cancel(order)
                raise RuntimeError(
                    f"Order {order.id} could not be completed within "
                    f"{CONFIG['max_ticks_per_order']} ticks."
                )
            self.tick()
            ticks += 1

        rider = self.rider_by_id(order.rider_id)
        return {
            "order": order,
            "rider": rider,
            "new_rider": bool(recruited),
            "trail": list(rider.trail) if rider else [],
            "ticks": ticks,
        }

    def check_consistency(self):
        """Verify that rider states and order records agree.

        Returns:
            List of human-readable issue descriptions (empty when consistent).
        """
        issues = []
        for rider in self.riders:
            if rider.state == IDLE and rider.orders:
                issues.append(f"rider {rider.rider_id} is idle but has orders")
            if rider.state != IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} is busy without orders")
        for order in self.order_manager.active_orders():
            if order.rider_id is not None and self.rider_by_id(order.rider_id) is None:
                issues.append(f"order {order.id} references unknown rider")
        return issues

    def save_state(self, path):
        """Persist parameters, riders and order history to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "config": dict(CONFIG),
            "funds": self.funds,
            "tick": self.current_tick,
            "rider_id_counter": get_value("rider_id_counter", 0),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)


def init_system():
    """Initialize global variables and create the system manager.

    Sets the default global state, applies the starting funds and recruits
    the first rider(s) if the funds allow it.

    Returns:
        The initialized SystemManager.
    """
    globalvar._init()
    system = SystemManager()
    set_value("funds", CONFIG["initial_funds"])
    system.recruit_if_funded()
    return system
