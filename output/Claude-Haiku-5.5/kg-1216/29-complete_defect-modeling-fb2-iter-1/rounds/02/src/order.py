"""Order management and rider assignment."""

import logging
from typing import List, Optional

import globalvar
from order_model import STATUS_COMPLETED, Order
from path_planner import manhattan
from rider import Rider

logger = logging.getLogger("dispatch.order")

DEFAULT_LOAD_PENALTY = 150


def find_best_rider_for_order(order: Order) -> Rider:
    """Choose the best rider for an order using a distance-first strategy.

    The score of each rider is its Manhattan distance to the restaurant plus
    a load penalty per already-assigned order. This keeps the closest rider
    first while spreading work across riders. Ties go to the lower rider id.

    Args:
        order: Order that needs a rider.

    Returns:
        The selected Rider.

    Raises:
        RuntimeError: If no riders exist.
    """
    riders: List[Rider] = globalvar.get_value("riders", [])
    if not riders:
        raise RuntimeError("No riders available")
    penalty = float(globalvar.get_value("load_penalty", DEFAULT_LOAD_PENALTY))

    def score(rider: Rider):
        """Return the (score, id) sort key for a rider."""
        distance = manhattan(rider.pos, order.restaurant_pos)
        return (distance + len(rider.orders) * penalty, rider.rider_id)

    return min(riders, key=score)


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        orders: Every order created in this session, in creation order.
        pending: Orders waiting for a rider.
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.orders: List[Order] = []
        self.pending: List[Order] = []

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order and queue it for assignment.

        Args:
            res_pos: Restaurant (x, y).
            cus_pos: Customer (x, y).

        Returns:
            The new Order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        self.pending.append(order)
        return order

    def assign_order(self, order: Order) -> Optional[Rider]:
        """Assign an order to the best rider.

        Args:
            order: Order to assign.

        Returns:
            The rider that accepted the order, or None if no rider exists
            (the order stays pending).
        """
        try:
            rider = find_best_rider_for_order(order)
        except RuntimeError:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        if order in self.pending:
            self.pending.remove(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def assign_pending(self) -> List[Rider]:
        """Try to assign every pending order.

        Returns:
            Riders that accepted an order during this call.
        """
        assigned: List[Rider] = []
        for order in list(self.pending):
            rider = self.assign_order(order)
            if rider is not None:
                assigned.append(rider)
        return assigned

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [order for order in self.orders if order.status != STATUS_COMPLETED]

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [order for order in self.orders if order.status == STATUS_COMPLETED]
