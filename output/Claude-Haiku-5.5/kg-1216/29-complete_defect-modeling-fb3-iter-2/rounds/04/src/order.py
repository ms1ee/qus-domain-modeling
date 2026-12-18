"""Order management: creation, rider selection and assignment."""

import logging
from typing import List, Optional

from globalvar import get_value
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)

# Load-balancing penalty (in map units) added per already-assigned order.
LOAD_PENALTY = 200


def _manhattan(x1: int, y1: int, x2: int, y2: int) -> int:
    """Return the Manhattan distance between two points."""
    return abs(x1 - x2) + abs(y1 - y2)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for an order.

    The score is the Manhattan distance from the rider to the restaurant plus
    a load penalty per active order, so the closest rider wins while busy
    riders are avoided. Ties are broken by the lowest rider ID.

    Args:
        order: The order to be assigned.

    Returns:
        The chosen Rider, or None if no rider exists.
    """
    riders = get_value("riders") or []
    best: Optional[Rider] = None
    best_key = None
    for rider in riders:
        score = (_manhattan(rider.x, rider.y, order.restaurant_x, order.restaurant_y)
                 + LOAD_PENALTY * len(rider.orders))
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        orders: All orders created in this session (shared global list).
    """

    def __init__(self) -> None:
        orders = get_value("orders")
        if orders is None:
            orders = []
            from globalvar import set_value
            set_value("orders", orders)
        self.orders: List[Order] = orders

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order from restaurant and customer positions.

        Args:
            res_pos: [restaurant_x, restaurant_y] in range 0-800.
            cus_pos: [customer_x, customer_y] in range 0-800.

        Returns:
            The newly created Order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("Order %s created", order.id)
        return order

    def assign_order(self, order: Order) -> Optional[Rider]:
        """Assign an order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            The rider the order was assigned to, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order %s", order.id)
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def active_orders(self) -> List[Order]:
        """Return orders that have not yet been completed."""
        return [o for o in self.orders if o.status != "completed"]

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [o for o in self.orders if o.status == "completed"]
