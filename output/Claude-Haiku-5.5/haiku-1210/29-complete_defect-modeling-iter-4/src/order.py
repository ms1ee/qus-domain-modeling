"""Order assignment and order management.

Assignment uses a distance-first strategy: the rider with the smallest
effective cost (distance to the restaurant plus a load penalty per order
already carried) receives the order. Ties are broken by rider id.
"""

import logging
from typing import TYPE_CHECKING, List, Optional, Tuple

from config import get_param
from globalvar import get_value, set_value
from order_model import STATUS_COMPLETED, STATUS_PENDING, Order

if TYPE_CHECKING:
    from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the best rider for an order.

    The score is ``manhattan(rider, restaurant) + load_penalty * len(orders)``,
    so the closest rider wins while busy riders are penalised for load
    balancing.

    Args:
        order: The order to assign.

    Returns:
        The chosen rider, or None when no rider exists.
    """
    riders = get_value("riders") or []
    penalty = int(get_param("load_penalty"))
    restaurant_x, restaurant_y = order.res_pos
    best: Optional["Rider"] = None
    best_score = 0
    for rider in riders:
        distance = abs(rider.x - restaurant_x) + abs(rider.y - restaurant_y)
        score = distance + penalty * len(rider.orders)
        if best is None or score < best_score or (
            score == best_score and rider.rider_id < best.rider_id
        ):
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    The order list is stored in the global variable ``"orders"``.
    """

    @property
    def orders(self) -> List[Order]:
        """Return the list of all orders (pending, active and completed)."""
        orders = get_value("orders")
        if orders is None:
            orders = []
            set_value("orders", orders)
        return orders

    def create_order(self, restaurant: Tuple[int, int], customer: Tuple[int, int]) -> Order:
        """Create and register a new order.

        Args:
            restaurant: Restaurant ``(x, y)`` in the range 0-800.
            customer: Customer ``(x, y)`` in the range 0-800.

        Returns:
            The newly created order.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        order = Order(restaurant, customer)
        self.orders.append(order)
        logger.debug("Created order %s", order.id)
        return order

    def assign(self, order: Order) -> Optional["Rider"]:
        """Assign an order to the best available rider.

        Args:
            order: The order to assign.

        Returns:
            The rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def submit_order(
        self, restaurant: Tuple[int, int], customer: Tuple[int, int]
    ) -> Tuple[Order, Optional["Rider"], Optional["Rider"]]:
        """Create an order, recruit a rider if funds allow, and assign it.

        Args:
            restaurant: Restaurant ``(x, y)``.
            customer: Customer ``(x, y)``.

        Returns:
            A tuple ``(order, assigned_rider, new_rider)``. ``assigned_rider``
            is None when the order stays pending; ``new_rider`` is the rider
            recruited during this call, or None.
        """
        order = self.create_order(restaurant, customer)
        system = get_value("system")
        new_rider = system.check_recruitment() if system is not None else None
        rider = self.assign(order)
        return order, rider, new_rider

    def assign_pending(self) -> int:
        """Try to assign every pending order.

        Returns:
            The number of orders assigned during this call.
        """
        count = 0
        for order in self.orders:
            if order.status == STATUS_PENDING and self.assign(order) is not None:
                count += 1
        return count

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [order for order in self.orders if order.status != STATUS_COMPLETED]

    def completed_orders(self) -> List[Order]:
        """Return completed orders."""
        return [order for order in self.orders if order.status == STATUS_COMPLETED]
