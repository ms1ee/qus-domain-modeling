"""System management: funds, rider recruitment, order dispatch, and ticks."""

import logging
import math

import globalvar
from config import get_config, save_json
from order import OrderManager, find_best_rider_for_order
from path_planner import PathPlanner
from rider import Rider, IDLE

logger = logging.getLogger(__name__)


class SystemManager:
    """Coordinates funds, riders, orders, and the simulation clock."""

    def __init__(self, cfg):
        """Create the manager with the given configuration dictionary."""
        self.config = cfg
        self.planner = PathPlanner()
        self.order_manager = OrderManager()

    @property
    def funds(self):
        """Current system fund balance."""
        return globalvar.get_value("funds", 0)

    @property
    def riders(self):
        """List of active riders."""
        return globalvar.get_value("riders", [])

    @property
    def tick(self):
        """Current simulated time."""
        return globalvar.get_value("current_tick", 0)

    @property
    def is_running(self):
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", True))

    def stop(self):
        """Request the main loop to exit."""
        globalvar.set_value("running", False)
        logger.info("System stop requested")

    def _add_funds(self, delta):
        """Adjust the fund balance by ``delta`` (may be negative)."""
        globalvar.set_value("funds", self.funds + delta)

    def try_recruit(self):
        """Hire a new rider if funds meet the threshold.

        The hiring cost is deducted from funds.

        Returns:
            Rider: The new rider, or None if no hire happened.
        """
        cfg = self.config
        if self.funds < cfg["hire_threshold"]:
            return None
        if len(self.riders) >= cfg["max_riders"]:
            logger.warning("Maximum rider count reached; no hire")
            return None
        new_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", new_id)
        self._add_funds(-cfg["hire_cost"])
        rider = Rider(new_id, speed=cfg["rider_speed"])
        self.riders.append(rider)
        logger.info("Rider %d recruited", new_id)
        return rider

    def submit_order(self, coords):
        """Create an order, recruit if needed, and assign the best rider.

        Args:
            coords: [restaurant_x, restaurant_y, customer_x, customer_y].

        Returns:
            dict with keys "order", "rider" (or None), "new_rider" (or None),
            "route" (list of points), and "eta_ticks" (int or None).
        """
        order = self.order_manager.create_order(coords)
        new_rider = self.try_recruit()
        rider = find_best_rider_for_order(order)
        if rider is None:
            self.order_manager.reject(order)
            return {"order": order, "rider": None, "new_rider": new_rider,
                    "route": [], "eta_ticks": None}

        self.order_manager.assign(order, rider)
        blocked = PathPlanner.occupied_nodes(self.riders, exclude=rider)
        route = self.planner.route(rider.position,
                                   [order.res_pos, order.cus_pos], blocked)
        length = PathPlanner.path_length(route)
        eta = math.ceil(length / rider.speed) if rider.speed > 0 else None
        return {"order": order, "rider": rider, "new_rider": new_rider,
                "route": route, "eta_ticks": eta}

    def tick(self, steps=1):
        """Advance the simulation by ``steps`` ticks.

        Every rider moves once per tick. Completed deliveries pay the
        delivery fee into system funds.

        Returns:
            list[Order]: Orders completed during these ticks.
        """
        completed = []
        for _ in range(steps):
            globalvar.set_value("current_tick", self.tick + 1)
            for rider in list(self.riders):
                rider.move()
            for order in self.order_manager.collect_completed():
                self._add_funds(self.config["delivery_fee"])
                completed.append(order)
            self.check_consistency()
        return completed

    def check_consistency(self):
        """Verify and repair rider/order state consistency.

        Returns:
            list[str]: Descriptions of repairs made (empty if none).
        """
        repairs = []
        for rider in self.riders:
            if rider.state != IDLE and not rider.orders:
                rider.state = IDLE
                rider.path = []
                rider.special_case = False
                repairs.append(f"rider {rider.rider_id} reset to idle")
        for order in self.order_manager.active:
            if order.status == "completed":
                repairs.append(f"order {order.id} completed but still active")
        for message in repairs:
            logger.warning("Consistency repair: %s", message)
        return repairs

    def status_snapshot(self):
        """Return a dictionary describing the current system state."""
        return {
            "funds": self.funds,
            "tick": self.tick,
            "rider_count": len(self.riders),
            "active_orders": len(self.order_manager.active),
            "riders": list(self.riders),
        }

    def export_state(self):
        """Return a JSON-serialisable snapshot of the system."""
        return {
            "config": self.config,
            "funds": self.funds,
            "tick": self.tick,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }

    def save_state(self, path):
        """Write the exported state to ``path`` as JSON."""
        save_json(path, self.export_state())


def init_system():
    """Initialise global variables and return a ready SystemManager.

    Sets funds to the configured initial value, an empty rider list,
    rider ID counter 0, running state True, and tick 0.

    Returns:
        SystemManager: The initialised system.
    """
    globalvar._init()
    cfg = get_config()
    globalvar.set_value("funds", cfg["initial_funds"])
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("current_tick", 0)
    logger.info("System initialised with funds %s", cfg["initial_funds"])
    return SystemManager(cfg)
