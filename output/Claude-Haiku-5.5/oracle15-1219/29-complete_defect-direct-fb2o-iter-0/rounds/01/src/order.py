"""Order management: creation, assignment, pending queue and completion."""

import logging
from typing import Any, Dict, List, Optional, Sequence

import globalvar
from order_model import Order
from path_planner import PathPlanner
from rider import Rider

logger = logging.getLogger(__name__)

# Penalty (in grid units) per order already queued on a rider. It spreads
# work across riders while keeping the closest rider as the main criterion.
LOAD_PENALTY = 200


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the rider that should receive ``order``.

    Strategy: closest rider first (Manhattan distance from the rider's current
    position to the restaurant), with a load penalty per queued order so that
    busy riders are not overloaded. Ties are broken by lower rider ID.

    Args:
        order: The order to assign.

    Returns:
        The best Rider, or None when no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    best: Optional[Rider] = None
    best_key = None
    for rider in riders:
        distance = PathPlanner.manhattan(rider.position, order.res_pos)
        score = distance + LOAD_PENALTY * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Keeps track of all orders and drives assignment and completion."""

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.orders: List[Order] = []       # full history
        self.pending: List[Order] = []      # waiting for a rider
        self.completed: List[Order] = []    # delivered orders

    def create_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Order:
        """Create and register a new order.

        Args:
            res_pos: Restaurant ``[x, y]``.
            cus_pos: Customer ``[x, y]``.

        Returns:
            The created Order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("order %d created", order.id)
        return order

    def assign(self, order: Order) -> Optional[Rider]:
        """Assign ``order`` to the best rider, or queue it as pending.

        Returns:
            The rider that received the order, or None if queued.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            if order not in self.pending:
                self.pending.append(order)
            logger.info("order %d queued: no rider available", order.id)
            return None
        if order in self.pending:
            self.pending.remove(order)
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def retry_pending(self) -> None:
        """Try to assign every pending order again."""
        for order in list(self.pending):
            self.assign(order)

    def record_completion(self, order: Order) -> None:
        """Record a finished delivery in the completed list."""
        if order not in self.completed:
            self.completed.append(order)
        logger.info(
            "order %d completed in %s ticks, distance %s",
            order.id, order.time_taken, order.distance,
        )

    def get_order(self, order_id: int) -> Optional[Order]:
        """Return the order with ``order_id`` or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [o for o in self.orders if o.status != "completed"]

    def snapshot(self) -> List[Dict[str, Any]]:
        """Serialise the full order history."""
        return [o.to_dict() for o in self.orders]
