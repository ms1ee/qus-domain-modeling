"""Order assignment: nearest-rider selection and order management.

Riders are chosen by Euclidean distance from the rider's current position to
the restaurant, so the closest rider is preferred. Riders already carrying
``MAX_ORDERS_PER_RIDER`` orders are skipped, and ties are broken by the
lighter load, which balances work across riders.
"""

import math
from typing import List, Optional, Sequence

from globalvar import get_value, set_value
from order_model import ASSIGNED, COMPLETED, PENDING, Order
from rider import Rider

MAX_ORDERS_PER_RIDER = 3


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Return the rider closest to the order's restaurant.

    Distance is ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``.
    Riders at their load limit are excluded. Ties are broken by fewer
    assigned orders, then by lower rider ID.

    Args:
        order: The order that needs a rider.

    Returns:
        The best ``Rider``, or ``None`` if no rider can accept the order.
    """
    rest_x, rest_y = order.res_pos
    best: Optional[Rider] = None
    best_key = None
    for rider in get_value("riders", []) or []:
        if len(rider.orders) >= MAX_ORDERS_PER_RIDER:
            continue
        distance = math.hypot(rider.x - rest_x, rider.y - rest_y)
        key = (distance, len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Create, dispatch and query orders stored in the global order list."""

    def __init__(self) -> None:
        """Ensure the global order history list exists."""
        if get_value("orders") is None:
            set_value("orders", [])

    @property
    def orders(self) -> List[Order]:
        """All orders ever created, in creation order."""
        return get_value("orders", [])

    def create_order(self, res_pos: Sequence[int],
                     cus_pos: Sequence[int]) -> Order:
        """Create an order from raw coordinates and store it.

        Args:
            res_pos: Restaurant ``(x, y)`` in the range 0-800.
            cus_pos: Customer ``(x, y)`` in the range 0-800.

        Returns:
            The newly created pending order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        return order

    def pending_orders(self) -> List[Order]:
        """Return orders that have not yet been assigned to a rider."""
        return [o for o in self.orders if o.status == PENDING]

    def active_orders(self) -> List[Order]:
        """Return orders that are assigned but not yet completed."""
        return [o for o in self.orders if o.status in (PENDING, ASSIGNED)]

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [o for o in self.orders if o.status == COMPLETED]

    def dispatch(self, order: Order) -> Optional[Rider]:
        """Assign ``order`` to the best available rider.

        Args:
            order: A pending order.

        Returns:
            The rider the order was assigned to, or ``None`` when no rider
            is available (the order then remains pending).
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        return rider
