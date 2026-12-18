"""System manager: funds, rider pool, order dispatch, and the tick loop."""

import logging
import math

import config
import globalvar
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager, find_best_rider_for_order
from path_planner import PathPlanner
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Coordinates riders, orders, funds, and the simulated clock.

    Attributes:
        settings: Effective configuration dictionary.
        funds: Current system funds (may be negative).
        rider_id_counter: Last rider ID issued.
        is_running: Whether the main loop should continue.
        current_tick: Simulated time in ticks.
        recruitment_cost: Funds deducted per recruited rider.
        max_riders: Maximum number of riders on duty.
        delivery_fee: Funds credited per completed delivery.
        riders: Dynamic list of Rider objects.
        path_planner: Shared PathPlanner instance.
        order_manager: OrderManager instance.
        display: DisplayManager instance.
        input_manager: InputManager instance.
    """

    def __init__(self, settings=None):
        """Create the system with the given or default settings.

        Args:
            settings: Optional settings dictionary.
        """
        self.settings = dict(settings or config.DEFAULT_SETTINGS)
        self.funds = int(self.settings["initial_funds"])
        self.rider_id_counter = 0
        self.is_running = True
        self.current_tick = 0
        self.recruitment_cost = int(self.settings["recruitment_cost"])
        self.max_riders = int(self.settings["max_riders"])
        self.delivery_fee = int(self.settings["delivery_fee"])
        self.riders = []
        self.path_planner = PathPlanner()
        self.order_manager = OrderManager()
        self.display = DisplayManager(self)
        self.input_manager = InputManager()
        globalvar.set_value("riders", self.riders)
        globalvar.set_value("current_tick", 0)
        globalvar.set_value("settings", self.settings)

    def has_idle_rider(self):
        """Return True if at least one rider is idle.

        Returns:
            True when a rider with state 0 exists.
        """
        return any(r.state == STATE_IDLE for r in self.riders)

    def can_recruit(self):
        """Return True if a new rider may be recruited now.

        Returns:
            True when the rider cap is not reached and funds cover the cost.
        """
        return (len(self.riders) < self.max_riders
                and self.funds >= self.recruitment_cost)

    def recruit_rider(self):
        """Recruit a new rider and deduct the recruitment cost.

        Returns:
            The newly created Rider.

        Raises:
            RuntimeError: If recruitment is not currently possible.
        """
        if not self.can_recruit():
            raise RuntimeError("Cannot recruit: rider cap reached or "
                               "insufficient funds")
        self.rider_id_counter += 1
        self.funds -= self.recruitment_cost
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Recruited rider %s (funds now %s)", rider.rider_id,
                    self.funds)
        return rider

    def remove_rider(self, rider_id):
        """Remove an idle rider with no orders from the pool.

        Args:
            rider_id: Identifier of the rider to remove.

        Raises:
            ValueError: If the rider does not exist or is still busy.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if rider.orders or rider.state != STATE_IDLE:
                    raise ValueError(f"Rider {rider_id} is still busy")
                self.riders.remove(rider)
                logger.info("Removed rider %s", rider_id)
                return
        raise ValueError(f"Rider {rider_id} does not exist")

    def dispatch_order(self, coords):
        """Create an order, recruit if needed, and assign it to a rider.

        Args:
            coords: Sequence ``[restaurant_x, restaurant_y, customer_x,
                customer_y]``.

        Returns:
            Dictionary describing the assignment, including the route for
            the assigned rider (starting at the rider's current position).

        Raises:
            ValueError: If the coordinates are invalid.
            RuntimeError: If no rider can serve the order.
        """
        order = self.order_manager.create_order(coords)
        new_rider = False
        if not self.has_idle_rider() and self.can_recruit():
            self.recruit_rider()
            new_rider = True

        rider = find_best_rider_for_order(order)
        if rider is None:
            self.order_manager.cancel(order)
            raise RuntimeError("No rider available and insufficient funds "
                               "to recruit one")

        self.order_manager.assign(order, rider)
        start = (rider.x, rider.y)
        points = self.path_planner.plan_route(
            start, [order.restaurant, order.customer])
        length = self.path_planner.route_length(start, points)
        eta = self.path_planner.estimate_ticks(length, rider.speed)
        return {
            "order_id": order.id,
            "restaurant": order.restaurant,
            "customer": order.customer,
            "rider_id": rider.rider_id,
            "new_rider": new_rider,
            "speed": rider.speed,
            "distance": order.distance,
            "route": [start] + points,
            "route_length": length,
            "estimated_ticks": eta,
        }

    def tick(self):
        """Advance the simulation by one tick.

        Every rider moves once. Completed deliveries credit the delivery fee
        to system funds.

        Returns:
            List of event dictionaries produced during this tick.
        """
        self.current_tick += 1
        globalvar.set_value("current_tick", self.current_tick)
        events = []
        for rider in list(self.riders):
            for event in rider.move():
                if event["event"] == "delivered_to_customer":
                    self.funds += self.delivery_fee
                    event = dict(event, fee=self.delivery_fee)
                events.append(event)
        return events

    def check_consistency(self):
        """Check the system for state inconsistencies.

        Returns:
            List of human-readable problem descriptions; empty when healthy.
        """
        issues = []
        if not isinstance(self.funds, int):
            issues.append("System funds are not an integer")
        ids = [r.rider_id for r in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("Duplicate rider IDs detected")
        for rider in self.riders:
            if rider.state not in (0, 1, 2):
                issues.append(f"Rider {rider.rider_id} has invalid state "
                              f"{rider.state}")
            if rider.state == STATE_IDLE and rider.orders:
                issues.append(f"Rider {rider.rider_id} is idle but holds "
                              f"{len(rider.orders)} order(s)")
            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(f"Rider {rider.rider_id} is busy without "
                              "orders")
        return issues

    def recover_state(self):
        """Repair common state inconsistencies.

        Returns:
            List of descriptions of the repairs made.
        """
        fixes = []
        for rider in self.riders:
            if rider.state not in (0, 1, 2):
                rider.state = STATE_IDLE
                rider.clear_route()
                fixes.append(f"Rider {rider.rider_id}: reset invalid state")
            if rider.state == STATE_IDLE and rider.orders:
                rider.state = 1
                rider.orders[0].status = "picking_up"
                fixes.append(f"Rider {rider.rider_id}: resumed pending order")
            elif rider.state != STATE_IDLE and not rider.orders:
                rider.state = STATE_IDLE
                rider.clear_route()
                fixes.append(f"Rider {rider.rider_id}: returned to idle")
        for fix in fixes:
            logger.warning("Recovered: %s", fix)
        return fixes

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the whole system.

        Returns:
            Dictionary with funds, clock, settings, riders, and orders.
        """
        return {
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "settings": self.settings,
            "riders": [r.to_dict() for r in self.riders],
            "orders": self.order_manager.to_list(),
        }

    def save_state(self, path=None):
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination path; defaults to the ``state_file`` setting.

        Returns:
            True if the file was written successfully.
        """
        target = path or self.settings.get("state_file",
                                           "dispatch_state.json")
        return config.save_json(target, self.to_dict())

    def shutdown(self):
        """Stop the main loop."""
        self.is_running = False
        logger.info("System shutdown requested at tick %s", self.current_tick)


def estimate_total_ticks(length, speed):
    """Return the ceiling of length divided by speed.

    Args:
        length: Distance in units.
        speed: Speed in units per tick.

    Returns:
        Integer tick count, or 0 when speed is not positive.
    """
    if speed <= 0:
        return 0
    return int(math.ceil(length / speed))


def init_system(settings_path=None):
    """Initialise global state and create the system manager.

    Args:
        settings_path: Optional path to a JSON configuration file.

    Returns:
        A fully initialised SystemManager.
    """
    globalvar._init()
    settings = config.load_settings(settings_path)
    system = SystemManager(settings)
    logger.info("System initialised with funds %s", system.funds)
    return system
