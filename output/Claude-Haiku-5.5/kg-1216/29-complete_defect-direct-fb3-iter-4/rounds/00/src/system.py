"""System initialisation and the core SystemManager."""

import json
import logging
import math

import config
import globalvar
from order import OrderManager
from path_planner import PathPlanner
from rider import Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Core coordinator for funds, riders, orders and the simulation clock.

    Shared state (funds, riders, tick, running flag) lives in the global
    variable store so every module sees the same values.
    """

    def __init__(self, params=None):
        """Create the manager.

        Args:
            params (dict or None): System parameters; defaults to
                ``config.default_config()``.
        """
        self.params = params if params is not None else \
            config.default_config()
        self.orders = OrderManager()
        self.planner = PathPlanner()

    # ------------------------------------------------------------------
    # Shared state accessors
    # ------------------------------------------------------------------
    @property
    def funds(self):
        """int: Current system fund balance (may be negative)."""
        return globalvar.get_value("funds", 0)

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def riders(self):
        """list[Rider]: All riders currently managed by the system."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def current_tick(self):
        """int: Current simulation tick."""
        return globalvar.get_value("tick", 0)

    @property
    def running(self):
        """bool: Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", True))

    def stop(self):
        """Request that the main loop terminate."""
        globalvar.set_value("running", False)

    # ------------------------------------------------------------------
    # Funds and recruitment
    # ------------------------------------------------------------------
    def add_funds(self, amount):
        """Add (or subtract) funds.

        Args:
            amount (int): Amount to add; negative values reduce funds.
        """
        self.funds = self.funds + int(amount)

    def recruit_rider(self):
        """Create a new idle rider with an auto-incremented ID.

        Returns:
            Rider: The newly created rider.
        """
        rider_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        rider = Rider(
            rider_id,
            speed=self.params["rider_speed"],
            spawn_position=self.params["spawn_position"],
            planner=self.planner,
        )
        self.riders.append(rider)
        logger.info("Recruited rider #%d", rider_id)
        return rider

    def check_recruitment(self):
        """Recruit a rider when funds reach the recruitment threshold.

        When funds are at least the threshold, one rider is created and
        the recruitment cost is deducted from the funds.

        Returns:
            bool: True if a rider was added.
        """
        if self.funds >= self.params["recruit_threshold"]:
            self.recruit_rider()
            self.funds = self.funds - self.params["recruit_cost"]
            return True
        return False

    # ------------------------------------------------------------------
    # Rider CRUD
    # ------------------------------------------------------------------
    def get_rider(self, rider_id):
        """Look up a rider by ID.

        Args:
            rider_id (int): Rider identifier.

        Returns:
            Rider or None: The matching rider.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id):
        """Remove an idle rider from the system.

        Args:
            rider_id (int): Rider identifier.

        Raises:
            KeyError: If the rider does not exist.
            RuntimeError: If the rider still has assigned orders.
        """
        rider = self.get_rider(rider_id)
        if rider is None:
            raise KeyError(f"rider #{rider_id} does not exist")
        if rider.orders:
            raise RuntimeError(f"rider #{rider_id} still has active orders")
        self.riders.remove(rider)
        logger.info("Removed rider #%d", rider_id)

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def tick(self, steps=1):
        """Advance the simulation by one or more ticks.

        Each tick increments the global clock and moves every rider. An
        exception raised by one rider is logged and that rider is recovered
        so the rest of the system continues.

        Args:
            steps (int): Number of ticks to simulate.

        Raises:
            ValueError: If steps is not positive.
        """
        if steps <= 0:
            raise ValueError("steps must be positive")
        for _ in range(steps):
            globalvar.set_value("tick", self.current_tick + 1)
            for rider in list(self.riders):
                try:
                    rider.move()
                except Exception:  # noqa: BLE001 - recovery path
                    logger.exception("Error moving rider #%d; recovering",
                                     rider.rider_id)
                    rider.recover()

    def place_order(self, restaurant, customer):
        """Create an order, collect its fee, recruit if needed and assign it.

        Args:
            restaurant (sequence): [x, y] restaurant location.
            customer (sequence): [x, y] customer location.

        Returns:
            dict: Keys ``order``, ``rider``, ``new_rider``, ``route``
                (waypoints for the assigned rider through restaurant and
                customer) and ``estimated_ticks``.

        Raises:
            ValueError: If coordinates are invalid.
            TypeError: If coordinates are not integers.
        """
        order = self.orders.create_order(restaurant, customer,
                                         tick=self.current_tick)
        self.add_funds(self.params["order_fee"])
        new_rider = self.check_recruitment()
        if not self.riders:
            # Recovery path: never leave an order without a rider.
            self.recruit_rider()
            new_rider = True
        rider = self.orders.assign_order(order)
        route = self.planner.plan_route(rider.position,
                                        [order.res_pos, order.cus_pos])
        length = self.planner.path_length(rider.position, route)
        estimated = math.ceil(length / rider.speed) if length else 0
        return {
            "order": order,
            "rider": rider,
            "new_rider": new_rider,
            "route": route,
            "estimated_ticks": estimated,
        }

    def status_snapshot(self):
        """Build a snapshot of the current system state.

        Returns:
            dict: Tick, funds, rider count and rider details.
        """
        return {
            "tick": self.current_tick,
            "funds": self.funds,
            "rider_count": len(self.riders),
            "riders": [rider.to_dict() for rider in self.riders],
        }

    def save_state(self, path):
        """Persist parameters, funds, riders and orders as JSON.

        Args:
            path (str): Destination file path.

        Returns:
            str: The path written.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "parameters": self.params,
            "funds": self.funds,
            "tick": self.current_tick,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.orders.all_orders()],
        }
        config.save_json(data, path)
        logger.info("State saved to %s", path)
        return path


def init_system(params=None):
    """Initialise global state and create the system manager.

    Resets the global store, sets the initial funds, and performs the
    initial recruitment check (which may create the first rider).

    Args:
        params (dict or None): System parameters; defaults to the built-in
            configuration.

    Returns:
        SystemManager: The initialised manager.
    """
    globalvar._init()
    manager = SystemManager(params)
    globalvar.set_value("funds", int(manager.params["initial_funds"]))
    manager.check_recruitment()
    logger.info("System initialised with %d rider(s)", len(manager.riders))
    return manager
