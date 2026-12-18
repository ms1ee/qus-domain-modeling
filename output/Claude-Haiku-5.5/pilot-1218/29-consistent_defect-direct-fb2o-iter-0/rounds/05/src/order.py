"""Order management and rider assignment."""

import logging
from typing import List, Optional, Sequence

import globalvar
from constants import ORDER_PENDING
from order_model import Order
from path_planner import PathPlanner
from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for an order.

    Ranking key (ascending): Euclidean distance from the rider's position to
    the restaurant, then the rider's current active order count, then rider id.
    Thus the closest rider is preferred, and among equally close riders the
    one with the fewest orders wins.

    Args:
        order: The order to assign.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    best: Optional[Rider] = None
    best_key = None
    for rider in riders:
        distance = PathPlanner.euclidean(rider.position, order.res_pos)
        key = (distance, rider.load(), rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates, tracks and assigns orders."""

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.orders: List[Order] = []

    def create_order(self, coords: Sequence[int]) -> Order:
        """Create and register an order from four coordinates.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The created Order.

        Raises:
            ValueError: If the sequence does not contain exactly four values.
        """
        if len(coords) != 4:
            raise ValueError("an order needs exactly four coordinates")
        order = Order((coords[0], coords[1]), (coords[2], coords[3]))
        self.orders.append(order)
        logger.info("Order #%s created: restaurant=%s customer=%s", order.id, order.res_pos, order.cus_pos)
        return order

    def pending_orders(self) -> List[Order]:
        """Return orders that have not been handed to any rider yet."""
        owned = set()
        for rider in globalvar.get_value("riders") or []:
            for order in rider.orders:
                owned.add(id(order))
        return [o for o in self.orders if o.status == ORDER_PENDING and id(o) not in owned]

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [o for o in self.orders if o.status == "completed"]

    def assign(self, order: Order) -> Optional[Rider]:
        """Assign ``order`` to the best rider.

        Returns:
            The rider the order was assigned to, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order #%s", order.id)
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order #%s assigned to rider #%s", order.id, rider.rider_id)
        return rider
