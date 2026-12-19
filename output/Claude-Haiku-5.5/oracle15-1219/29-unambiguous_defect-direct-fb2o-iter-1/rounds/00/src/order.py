"""Order management: creation, rider assignment and completion tracking."""

import logging
from typing import List, Optional, Tuple

import globalvar
from order_model import Order
from path_planner import PathPlanner
from rider import Rider
from system import SystemManager

logger = logging.getLogger(__name__)


class NoRiderAvailableError(RuntimeError):
    """Raised when no rider can take an order."""


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the rider that should serve ``order``.

    Strategy (distance-first with load balancing):
        1. If an idle rider exists, choose the nearest one to the restaurant.
        2. Otherwise, recruit a new rider at the depot if funds and the rider
           cap allow it.
        3. Otherwise, choose the rider minimising
           ``distance + active_orders * load_penalty`` among riders below the
           per-rider order limit.

    Args:
        order: The order to be assigned (not yet appended to any rider).

    Returns:
        The chosen rider, or None if no rider can take the order.
    """
    system = SystemManager()
    config = system.config
    max_load = int(config["max_orders_per_rider"])
    penalty = int(config["load_penalty"])
    riders = system.riders

    idle = [rider for rider in riders if rider.is_available()]
    if idle:
        return min(
            idle,
            key=lambda r: (PathPlanner.manhattan(r.pos(), order.res_pos), r.rider_id),
        )

    recruited = system.recruit_rider()
    if recruited is not None:
        return recruited

    candidates = [rider for rider in riders if rider.active_order_count() < max_load]
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda r: (
            PathPlanner.manhattan(r.pos(), order.res_pos)
            + r.active_order_count() * penalty,
            r.rider_id,
        ),
    )


class OrderManager:
    """Creates, assigns and tracks delivery orders."""

    def __init__(self) -> None:
        self.system = SystemManager()

    @staticmethod
    def _orders() -> List[Order]:
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    def create_order(self, res_pos: Tuple[int, int], cus_pos: Tuple[int, int]) -> Order:
        """Create an order and register it globally.

        Args:
            res_pos: Restaurant coordinates ``(x, y)`` in 0-800.
            cus_pos: Customer coordinates ``(x, y)`` in 0-800.

        Returns:
            The newly created order.

        Raises:
            ValueError: If a coordinate is outside the map.
        """
        for value in (*res_pos, *cus_pos):
            if not 0 <= int(value) <= 800:
                raise ValueError(f"Coordinate {value} is outside 0-800.")
        order = Order(res_pos, cus_pos)
        self._orders().append(order)
        logger.info("Order %s created: %s -> %s", order.id, order.res_pos, order.cus_pos)
        return order

    @staticmethod
    def assign(order: Order, rider: Rider) -> None:
        """Assign ``order`` to ``rider`` by appending it to the rider's list."""
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)

    def submit(self, res_pos: Tuple[int, int], cus_pos: Tuple[int, int]) -> Tuple[Order, Rider, bool]:
        """Create an order, choose a rider and assign the order.

        Args:
            res_pos: Restaurant coordinates.
            cus_pos: Customer coordinates.

        Returns:
            Tuple ``(order, rider, recruited)`` where ``recruited`` is True
            if a new rider was created for this order.

        Raises:
            NoRiderAvailableError: If no rider can serve the order.
        """
        order = self.create_order(res_pos, cus_pos)
        before = len(self.system.riders)
        rider = find_best_rider_for_order(order)
        if rider is None:
            self._orders().remove(order)
            raise NoRiderAvailableError(
                "No rider available: funds are insufficient and all riders are at capacity."
            )
        recruited = len(self.system.riders) > before
        self.assign(order, rider)
        return order, rider, recruited

    def completed_count(self) -> int:
        """Return the number of completed orders."""
        return sum(1 for order in self._orders() if order.status == "completed")

    def active_orders(self) -> List[Order]:
        """Return orders that are assigned but not yet completed."""
        return [
            order
            for order in self._orders()
            if order.status in ("assigned", "picking_up", "delivering")
        ]
