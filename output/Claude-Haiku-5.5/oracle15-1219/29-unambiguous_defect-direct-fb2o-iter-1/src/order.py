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


def _nearest_rider(riders: List[Rider], order: Order) -> Rider:
    """Return the rider nearest to the order's restaurant.

    Ties are broken by fewer active orders, then by rider ID.
    """
    return min(
        riders,
        key=lambda r: (
            PathPlanner.manhattan(r.pos(), order.res_pos),
            r.active_order_count(),
            r.rider_id,
        ),
    )


def _recruit(system: SystemManager, force: bool = False) -> Optional[Rider]:
    """Recruit a new rider at its default road position.

    Args:
        system: The system manager holding funds and the rider list.
        force: If True, recruit even when funds or the rider cap do not
            allow it (funds may go negative, as the PRD permits).

    Returns:
        The new rider, or None if recruitment was not allowed.
    """
    if not force and not system.can_recruit():
        return None
    config = system.config
    rider_id = system.next_rider_id()
    system.funds = system.funds - int(config["recruit_cost"])
    rider = Rider(rider_id, speed=int(config["rider_speed"]))
    system.riders.append(rider)
    logger.info("Recruited rider %s; funds=%s", rider_id, system.funds)
    return rider


def find_best_rider_for_order(order: Order) -> Rider:
    """Select the nearest rider that can serve ``order``.

    Strategy (distance-first, street-grid distance):
        1. Among riders below the per-rider order limit, choose the one with
           the smallest Manhattan distance to the restaurant. Ties are broken
           by fewer active orders (load balancing), then by ID.
        2. If no rider has spare capacity, recruit a new rider when funds
           and the rider cap allow it.
        3. Otherwise fall back to the nearest rider overall; if there are no
           riders at all, one is created so that the order can be served.

    Args:
        order: The order to be assigned (not yet appended to any rider).

    Returns:
        The chosen rider (always a Rider instance).
    """
    system = SystemManager()
    max_load = int(system.config["max_orders_per_rider"])
    riders = system.riders

    candidates = [rider for rider in riders if rider.active_order_count() < max_load]
    if candidates:
        return _nearest_rider(candidates, order)

    recruited = _recruit(system)
    if recruited is not None:
        return recruited

    if riders:
        return _nearest_rider(riders, order)
    return _recruit(system, force=True)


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
        """
        order = self.create_order(res_pos, cus_pos)
        before = len(self.system.riders)
        rider = find_best_rider_for_order(order)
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
