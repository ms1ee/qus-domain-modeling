"""Order management: creation, assignment and best-rider selection."""

import logging
from typing import List, Optional

import globalvar
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for an order.

    Score = Manhattan distance from rider to restaurant plus a load penalty
    per already-assigned order. Closest rider is preferred, while the penalty
    spreads work across riders (competitive, load-balanced assignment).
    Ties are broken by rider ID.

    Args:
        order: The order to assign.

    Returns:
        The selected :class:`Rider`, or ``None`` if no riders exist.
    """
    riders: List[Rider] = globalvar.get_value("riders", []) or []
    if not riders:
        return None
    penalty = globalvar.config_value("load_penalty")

    def score(rider: Rider):
        distance = (abs(rider.x - order.restaurant_x)
                    + abs(rider.y - order.restaurant_y))
        return (distance + penalty * len(rider.orders), distance, rider.rider_id)

    return min(riders, key=score)


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        orders: All orders created in this session (history included).
    """

    def __init__(self) -> None:
        self.orders: List[Order] = []

    def create_order(self, res_pos, cus_pos) -> Order:
        """Validate coordinates and create a new pending order.

        Raises:
            ValueError / TypeError: On invalid coordinates.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("order %s created", order.id)
        return order

    def assign_order(self, order: Order) -> Rider:
        """Assign ``order`` to the best available rider.

        The order is appended to the rider's order list and the planned
        distance (rider -> restaurant -> customer) is recorded.

        Raises:
            RuntimeError: If no rider is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            raise RuntimeError("no rider available to accept the order")
        distance = (abs(rider.x - order.restaurant_x)
                    + abs(rider.y - order.restaurant_y)
                    + abs(order.restaurant_x - order.customer_x)
                    + abs(order.restaurant_y - order.customer_y))
        order.distance = float(distance)
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def discard(self, order: Order) -> None:
        """Remove an order that could not be assigned."""
        if order in self.orders:
            self.orders.remove(order)

    def active_orders(self) -> List[Order]:
        """Return orders that have not been completed."""
        return [o for o in self.orders if o.is_active()]

    def completed_orders(self) -> List[Order]:
        """Return delivered orders."""
        return [o for o in self.orders if not o.is_active()]
