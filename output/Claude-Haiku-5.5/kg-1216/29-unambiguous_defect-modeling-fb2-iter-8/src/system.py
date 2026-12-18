"""Core system management: funds, rider recruitment, dispatch and the tick loop."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from typing import List, Optional, Sequence

import globalvar
from config import DEFAULT_CONFIG_PATH, Config
from order import OrderManager, find_best_rider_for_order
from order_model import Order
from path_planner import PathPlanner, Route
from rider import Rider

logger = logging.getLogger(__name__)


@dataclass
class DispatchResult:
    """Outcome of creating an order.

    Attributes:
        order: The created order.
        rider: The rider assigned to the order, or None if queued.
        new_rider: True if a rider was recruited for this order.
        route: Planned route for the assigned rider, or None if queued.
        queued: True if no rider could take the order yet.
    """

    order: Order
    rider: Optional[Rider]
    new_rider: bool
    route: Optional[Route]
    queued: bool


class SystemManager:
    """Owns funds, riders, orders and the simulated clock."""

    def __init__(self, config: Optional[Config] = None) -> None:
        """Create the manager from ``config`` (defaults if omitted).

        Args:
            config: System parameters.
        """
        self.config = config if config is not None else Config()
        self.funds = int(self.config.initial_funds)
        self.rider_id_counter = 0
        self.is_running = True
        self.current_tick = 0
        self.recruitment_cost = int(self.config.recruitment_cost)
        self.order_manager = OrderManager()
        self.path_planner = PathPlanner()
        if globalvar.get_value("riders") is None:
            globalvar.set_value("riders", [])
        globalvar.set_value("tick", 0)
        globalvar.set_value("is_running", True)

    # ------------------------------------------------------------------ #
    # Rider management (CRUD)
    # ------------------------------------------------------------------ #
    @property
    def riders(self) -> List[Rider]:
        """Return the live rider list stored in the global variable store."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def recruit_rider(self) -> Optional[Rider]:
        """Recruit a new rider if funds and the rider limit allow.

        Returns:
            The new Rider, or None if recruitment was not possible.
        """
        if len(self.riders) >= self.config.max_riders:
            return None
        if self.funds < self.recruitment_cost:
            return None
        self.funds -= self.recruitment_cost
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter, speed=self.config.rider_speed)
        self.riders.append(rider)
        logger.info("Recruited rider %d (funds now %d).", rider.rider_id, self.funds)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider (one without orders).

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.load > 0:
            return False
        self.riders.remove(rider)
        logger.info("Removed rider %d.", rider_id)
        return True

    def ensure_minimum_riders(self) -> None:
        """Recruit riders until the configured minimum is reached."""
        while len(self.riders) < self.config.min_riders:
            if self.recruit_rider() is None:
                break

    def _needs_recruitment(self) -> bool:
        """Return True when no rider is idle and a new rider can be afforded."""
        if len(self.riders) >= self.config.max_riders:
            return False
        if any(rider.load == 0 for rider in self.riders):
            return False
        return self.funds >= self.recruitment_cost

    # ------------------------------------------------------------------ #
    # Dispatch
    # ------------------------------------------------------------------ #
    def _select_rider(self, order: Order) -> Optional[Rider]:
        """Return the best rider for ``order`` within the load limit."""
        return find_best_rider_for_order(order, self.config.max_rider_load)

    def estimate_route(self, rider: Rider, order: Order) -> Route:
        """Estimate the route from the rider's position through the order.

        Args:
            rider: The rider that would serve the order.
            order: The order to estimate.

        Returns:
            A Route visiting the restaurant and then the customer.
        """
        return self.path_planner.route_for(
            rider.position, [order.res_pos, order.cus_pos], rider.speed, order.id)

    def dispatch_order(self, values: Sequence[object]) -> DispatchResult:
        """Create an order and assign it to a rider.

        A new rider is recruited first if nobody is idle and funds allow.
        If no rider has spare capacity the order is queued and assigned on a
        later tick.

        Args:
            values: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            A DispatchResult describing the outcome.
        """
        order = self.order_manager.create_order(values)
        recruited = None
        if self._needs_recruitment():
            recruited = self.recruit_rider()
        rider = self._select_rider(order)
        if rider is None:
            self.order_manager.enqueue(order)
            logger.info("Order %d queued (no rider capacity).", order.id)
            return DispatchResult(order, None, recruited is not None, None, True)
        rider.assign_order(order)
        route = self.estimate_route(rider, order)
        return DispatchResult(order, rider, recruited is not None, route, False)

    def _process_queue(self) -> None:
        """Assign queued orders in arrival order while capacity exists."""
        manager = self.order_manager
        while manager.pending:
            order = manager.pending[0]
            if self._needs_recruitment():
                self.recruit_rider()
            rider = self._select_rider(order)
            if rider is None:
                break
            manager.pending.pop(0)
            rider.assign_order(order)

    # ------------------------------------------------------------------ #
    # Simulation clock
    # ------------------------------------------------------------------ #
    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Steps: assign queued orders, move every rider, then credit funds for
        every order delivered during this tick.
        """
        if not self.is_running:
            return
        self.current_tick += 1
        globalvar.set_value("tick", self.current_tick)
        self._process_queue()
        before = sum(rider.completed_count for rider in self.riders)
        for rider in list(self.riders):
            rider.move()
        after = sum(rider.completed_count for rider in self.riders)
        delivered = max(0, after - before)
        if delivered:
            self.funds += delivered * self.config.delivery_fee

    def shutdown(self) -> None:
        """Stop the main loop and mark the global running flag as False."""
        self.is_running = False
        globalvar.set_value("is_running", False)

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    def save_state(self, path: Optional[str] = None) -> bool:
        """Save riders, orders, funds and clock to a JSON file.

        The file is written to a temporary name first and then moved into
        place, so an interrupted write does not corrupt the previous state.

        Args:
            path: Destination file; defaults to ``config.state_path``.

        Returns:
            True on success, False if the file could not be written.
        """
        target = path or self.config.state_path
        data = {
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "recruitment_cost": self.recruitment_cost,
            "config": self.config.to_dict(),
            "riders": [
                {**rider.snapshot(), "completed_count": rider.completed_count}
                for rider in self.riders
            ],
            "pending_order_ids": [order.id for order in self.order_manager.pending],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }
        temp_path = target + ".tmp"
        try:
            with open(temp_path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
            os.replace(temp_path, target)
        except OSError as exc:
            logger.error("Could not save state to %s: %s", target, exc)
            return False
        logger.info("State saved to %s.", target)
        return True


def init_system(config_path: str = DEFAULT_CONFIG_PATH) -> SystemManager:
    """Initialise global variables, load configuration and create the system.

    Args:
        config_path: Path of the JSON configuration file.

    Returns:
        A ready-to-use SystemManager with the minimum number of riders.
    """
    globalvar._init()
    config = Config.load(config_path)
    system = SystemManager(config)
    system.ensure_minimum_riders()
    return system
