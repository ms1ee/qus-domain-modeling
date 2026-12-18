"""System-level state management and the simulation tick loop."""

import logging
from typing import List, Optional

import globalvar
from config import DEFAULT_CONFIG
from grid import path_length
from order import OrderManager
from rider import Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Manages funds, riders, orders and the simulated clock."""

    def __init__(self, config: Optional[dict] = None):
        """Create the manager using the given configuration.

        Args:
            config: Configuration overrides merged over the defaults.
        """
        self.config = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        self.order_manager = OrderManager()

    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        value = globalvar.get_value("funds")
        return value if value is not None else 0

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """List of all riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def current_tick(self) -> int:
        """Current simulated time."""
        value = globalvar.get_value("current_tick")
        return value if value is not None else 0

    @property
    def rider_id_counter(self) -> int:
        """Last rider identifier handed out."""
        value = globalvar.get_value("rider_id_counter")
        return value if value is not None else 0

    @property
    def running(self) -> bool:
        """Main loop control flag."""
        return bool(globalvar.get_value("running"))

    @running.setter
    def running(self, value: bool) -> None:
        globalvar.set_value("running", bool(value))

    def create_rider(self) -> Rider:
        """Create a new rider with an auto-incremented ID.

        Returns:
            The newly created idle rider.
        """
        new_id = self.rider_id_counter + 1
        globalvar.set_value("rider_id_counter", new_id)
        rider = Rider(new_id, speed=int(self.config["rider_speed"]))
        self.riders.append(rider)
        logger.info("Rider %d recruited", new_id)
        return rider

    def hire_riders(self) -> List[Rider]:
        """Recruit riders while funds meet the hiring threshold.

        Each hire costs ``hire_cost`` from the funds. Hiring stops at
        ``max_riders``.

        Returns:
            List of riders created by this call.
        """
        hired: List[Rider] = []
        threshold = int(self.config["hire_threshold"])
        cost = int(self.config["hire_cost"])
        max_riders = int(self.config["max_riders"])
        while self.funds >= threshold and len(self.riders) < max_riders:
            self.funds = self.funds - cost
            hired.append(self.create_rider())
        return hired

    def submit_order(self, restaurant_xy, customer_xy) -> dict:
        """Create an order, recruit if needed, and assign it.

        Args:
            restaurant_xy: Restaurant coordinates ``(x, y)``.
            customer_xy: Customer coordinates ``(x, y)``.

        Returns:
            Dictionary with keys ``order``, ``restaurant``, ``customer``,
            ``new_riders``, ``rider``, ``route``, ``distance`` and ``eta``.
        """
        new_riders = self.hire_riders()
        order = self.order_manager.create_order(restaurant_xy, customer_xy)
        rider = self.order_manager.assign(order)
        route = None
        distance = 0
        eta = 0
        if rider is None:
            self.order_manager.enqueue(order)
            logger.info("Order %d queued: no idle rider", order.id)
        else:
            route = [rider.position] + rider.route_points()
            distance = path_length(route)
            speed = rider.speed
            eta = -(-distance // speed)
            order.distance = 0
        return {
            "order": order,
            "restaurant": order.restaurant,
            "customer": order.customer,
            "new_riders": new_riders,
            "rider": rider,
            "route": route,
            "distance": distance,
            "eta": eta,
        }

    def tick(self, count: int = 1) -> None:
        """Advance the simulation by ``count`` ticks.

        Each tick increments the clock, moves every rider, recruits riders
        if funds allow, and dispatches pending orders. Exceptions raised by a
        single rider are logged and do not stop the simulation.

        Args:
            count: Number of ticks to run.
        """
        for _ in range(int(count)):
            globalvar.set_value("current_tick", self.current_tick + 1)
            for rider in list(self.riders):
                try:
                    rider.move()
                except Exception:  # error recovery: keep simulation running
                    logger.exception("Rider %d failed during move", rider.rider_id)
                    rider.state = 0
            self.hire_riders()
            self.order_manager.dispatch_pending()


def init_system(config: Optional[dict] = None) -> SystemManager:
    """Initialise global variables and the system on start-up.

    Sets funds, counters and running state, then recruits the initial
    riders when the starting funds meet the hiring threshold.

    Args:
        config: Optional configuration overrides.

    Returns:
        The initialised ``SystemManager``.
    """
    globalvar._init()
    cfg = dict(DEFAULT_CONFIG)
    if config:
        cfg.update(config)
    globalvar.set_value("config", cfg)
    globalvar.set_value("funds", int(cfg["starting_funds"]))
    system = SystemManager(cfg)
    system.hire_riders()
    return system
