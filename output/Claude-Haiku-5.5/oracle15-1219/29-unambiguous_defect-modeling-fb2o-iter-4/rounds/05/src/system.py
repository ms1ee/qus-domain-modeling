"""System manager: funds, rider pool, simulation clock and persistence."""

import json
import logging
import math

import config
import globalvar
from grid import Grid
from order import OrderManager
from path_planner import PathPlanner
from rider import IDLE, Rider

logger = logging.getLogger(__name__)

_GRID = Grid()


class SystemManager:
    """Coordinates funds, riders, orders and the simulation clock."""

    def __init__(self, order_manager=None):
        """Create the system manager.

        Args:
            order_manager: Optional :class:`OrderManager`. A new one is
                created when None.
        """
        self.order_manager = order_manager if order_manager is not None else OrderManager()
        self.planner = PathPlanner(_GRID)
        self.recruitment_cost = int(config.SETTINGS["recruitment_cost"])
        self.max_riders = int(config.SETTINGS["max_riders"])

    @property
    def funds(self):
        """System fund balance (integer, may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def rider_id_counter(self):
        """Last issued rider ID."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value):
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def is_running(self):
        """True while the main loop should keep running."""
        return bool(globalvar.get_value("is_running", False))

    @is_running.setter
    def is_running(self, value):
        globalvar.set_value("is_running", bool(value))

    @property
    def current_tick(self):
        """Current simulated time in ticks."""
        return int(globalvar.get_value("current_tick", 0))

    @current_tick.setter
    def current_tick(self, value):
        globalvar.set_value("current_tick", int(value))

    @property
    def riders(self):
        """The dynamic list of Rider objects."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    def stop(self):
        """Signal the main loop to exit."""
        self.is_running = False

    def get_rider(self, rider_id):
        """Return the rider with ``rider_id``, or None if it does not exist."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def create_rider(self):
        """Create a new rider with an auto-incremented ID.

        Returns:
            Rider: The newly created rider.
        """
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Recruited rider %s", rider.rider_id)
        return rider

    def remove_rider(self, rider_id):
        """Remove an idle rider that has no orders.

        Returns:
            bool: True if the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.state != IDLE or rider.orders:
            return False
        self.riders.remove(rider)
        return True

    def recruit_if_needed(self):
        """Recruit a rider when none is idle and funds allow it.

        Returns:
            bool: True if a rider was recruited.
        """
        if any(rider.state == IDLE for rider in self.riders):
            return False
        if len(self.riders) >= self.max_riders:
            return False
        if self.funds < self.recruitment_cost:
            return False
        self.funds = self.funds - self.recruitment_cost
        self.create_rider()
        return True

    def submit_order(self, restaurant_x, restaurant_y, customer_x, customer_y):
        """Create an order, recruit if needed, and assign it to a rider.

        Returns:
            dict: Keys ``order``, ``rider``, ``new_rider`` (bool), ``route``
            (list of waypoints from the rider to the restaurant and then the
            customer), ``distance`` (float) and ``eta`` (ticks).

        Raises:
            ValueError: If coordinates are invalid.
            RuntimeError: If no rider can serve the order.
        """
        order = self.order_manager.create_order(
            restaurant_x, restaurant_y, customer_x, customer_y
        )
        new_rider = self.recruit_if_needed()
        rider = self.order_manager.assign_order(order)
        if rider is None:
            self.order_manager.remove_order(order)
            raise RuntimeError(
                "no rider is available and funds are insufficient to recruit one"
            )

        route = self.planner.plan_multi(rider.position, [order.res_pos, order.cus_pos])
        distance = self.planner.path_length(rider.position, route)
        eta = math.ceil(distance / rider.speed) if rider.speed > 0 else 0
        return {
            "order": order,
            "rider": rider,
            "new_rider": new_rider,
            "route": route,
            "distance": distance,
            "eta": eta,
        }

    def tick(self):
        """Advance the simulation by one tick.

        The clock is incremented first, then every rider moves. Failing riders
        are reset to idle so the loop keeps running.
        """
        if not self.is_running:
            return
        self.current_tick = self.current_tick + 1
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pylint: disable=broad-except
                logger.exception("Rider %s failed during tick; resetting", rider.rider_id)
                rider.recover()
        self.check_consistency()

    def check_consistency(self):
        """Verify and repair state invariants.

        Returns:
            list[str]: Descriptions of the problems found and repaired.
        """
        issues = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)

            if rider.state != IDLE and not rider.orders:
                rider.recover()
                issues.append(f"rider {rider.rider_id} had no orders while busy; reset to idle")

            for order in list(rider.orders):
                if order.status == "completed" or order.rider_id != rider.rider_id:
                    rider.orders.remove(order)
                    issues.append(
                        f"removed inconsistent order {order.id} from rider {rider.rider_id}"
                    )

        for issue in issues:
            logger.warning("Consistency check: %s", issue)
        return issues

    def save_state(self, path):
        """Write system parameters, riders and orders to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            str: The path that was written.
        """
        data = {
            "tick": self.current_tick,
            "funds": self.funds,
            "settings": dict(config.SETTINGS),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        return path


def init_system(config_path=None):
    """Initialize global state and return a ready-to-use system manager.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        SystemManager: The initialized system manager.
    """
    settings = config.load_config(config_path)
    level_name = str(settings.get("log_level", "WARNING")).upper()
    level = getattr(logging, level_name, logging.WARNING)
    if not isinstance(level, int):
        level = logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    globalvar._init()  # pylint: disable=protected-access
    manager = SystemManager()
    globalvar.set_value("system", manager)
    logger.info("System initialized with funds %s", manager.funds)
    return manager
