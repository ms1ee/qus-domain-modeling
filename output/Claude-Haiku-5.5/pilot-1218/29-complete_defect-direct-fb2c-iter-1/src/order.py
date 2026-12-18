"""Order management: creation, assignment and the pending queue."""

import logging
from typing import List, Optional

from globalvar import get_value
from order_model import ORDER_PENDING, Order, manhattan, validate_coordinate
from rider import Rider

logger = logging.getLogger(__name__)

DEFAULT_MAX_QUEUE = 3
LOAD_PENALTY = 100


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for an order using a distance-first strategy.

    The score of a candidate rider is its Manhattan distance to the
    restaurant plus a penalty per already-assigned order. This gives the
    closest rider priority while balancing load among riders. Ties are
    resolved in favour of the lower rider ID.

    Args:
        order: The order needing a rider.

    Returns:
        The selected ``Rider``, or ``None`` if no rider can accept it.
    """
    riders = get_value("riders", []) or []
    config = get_value("config", {}) or {}
    max_queue = int(config.get("max_queue_per_rider", DEFAULT_MAX_QUEUE))

    best: Optional[Rider] = None
    best_score = 0
    for rider in riders:
        load = len(rider.orders)
        if load >= max_queue:
            continue
        distance = manhattan(rider.position, order.res_center)
        score = distance + LOAD_PENALTY * load
        if (
            best is None
            or score < best_score
            or (score == best_score and rider.rider_id < best.rider_id)
        ):
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates orders, assigns them to riders and keeps the pending queue."""

    def create_order(self, values: List[int]) -> Order:
        """Create and register a new order.

        Args:
            values: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The newly created ``Order``.

        Raises:
            ValueError: If the list length or any coordinate is invalid.
            TypeError: If a coordinate is not an integer.
        """
        if len(values) != 4:
            raise ValueError(
                "expected 4 coordinates: restaurant_x restaurant_y "
                "customer_x customer_y"
            )
        restaurant = (validate_coordinate(values[0]), validate_coordinate(values[1]))
        customer = (validate_coordinate(values[2]), validate_coordinate(values[3]))
        order = Order(restaurant, customer)
        get_value("orders").append(order)
        logger.info("created order %s", order.id)
        return order

    def assign_order(self, order: Order) -> Optional[Rider]:
        """Assign an order to the best rider, or queue it as pending.

        Args:
            order: The order to assign.

        Returns:
            The rider that received the order, or ``None`` if the order was
            added to the pending queue.
        """
        pending = get_value("pending_orders")
        rider = find_best_rider_for_order(order)
        if rider is None:
            order.status = ORDER_PENDING
            if order not in pending:
                pending.append(order)
            logger.info("order %s queued (no rider available)", order.id)
            return None
        order.assign_to(rider.rider_id)
        if order in pending:
            pending.remove(order)
        return rider

    def process_pending(self) -> List[Order]:
        """Try to assign every pending order.

        Returns:
            Orders that were assigned during this call.
        """
        assigned: List[Order] = []
        for order in list(get_value("pending_orders", [])):
            if self.assign_order(order) is not None:
                assigned.append(order)
        return assigned
