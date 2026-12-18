"""Order assignment and order-management logic."""

import logging
import math
from typing import TYPE_CHECKING, List, Optional, Tuple

import globalvar
from config import MAX_ORDERS_PER_RIDER, ORDER_COMPLETED, ORDER_PENDING
from order_model import Order

if TYPE_CHECKING:  # pragma: no cover - typing only
    from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Find the rider closest to the order's restaurant.

    Distance is Euclidean: ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``.
    Riders already holding ``MAX_ORDERS_PER_RIDER`` orders are skipped. Ties are
    broken by the lighter load, which balances work among riders.

    Args:
        order: Order to be assigned.

    Returns:
        Rider | None: The best rider, or None when no rider has spare capacity.
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_key = None
    for rider in riders:
        load = len(rider.orders)
        if load >= MAX_ORDERS_PER_RIDER:
            continue
        distance = math.sqrt((rider.x - order.res_pos[0]) ** 2
                             + (rider.y - order.res_pos[1]) ** 2)
        key = (distance, load, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and queries orders."""

    @staticmethod
    def all_orders() -> List[Order]:
        """Return every order recorded in the system history."""
        return list(globalvar.get_value("orders") or [])

    def create_order(self, res_pos: Tuple[int, int], cus_pos: Tuple[int, int]) -> Order:
        """Create an order from raw coordinates and store it in history.

        Args:
            res_pos: Restaurant ``(x, y)`` in range 0-800.
            cus_pos: Customer ``(x, y)`` in range 0-800.

        Returns:
            Order: The newly created order.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        logger.info("Created order #%d restaurant=%s customer=%s",
                    order.id, order.res_pos, order.cus_pos)
        return order

    def pending_orders(self) -> List[Order]:
        """Return orders that have not yet been assigned to a rider."""
        return [o for o in self.all_orders() if o.status == ORDER_PENDING]

    def assign_order(self, order: Order) -> Optional["Rider"]:
        """Assign an order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            Rider | None: The rider that received the order, or None.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order #%d assigned to rider #%d", order.id, rider.rider_id)
        return rider

    def retry_pending(self) -> List[Tuple[Order, "Rider"]]:
        """Try to assign every pending order.

        Returns:
            list: ``(order, rider)`` pairs for the orders assigned in this call.
        """
        assigned = []
        for order in self.pending_orders():
            rider = self.assign_order(order)
            if rider is not None:
                assigned.append((order, rider))
        return assigned

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [o for o in self.all_orders() if o.status == ORDER_COMPLETED]
