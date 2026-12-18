"""Order management: creation, rider assignment and lifecycle queries."""

import logging
from typing import List, Optional, Sequence

from globalvar import get_value
from order_model import Order
from path_planner import manhattan
from rider import Rider

logger = logging.getLogger(__name__)

LOAD_PENALTY = 200


def find_best_rider_for_order(order: Order) -> Rider:
    """Choose the rider that should take ``order``.

    Strategy: closest rider first. Each rider's score is its Manhattan
    distance to the restaurant plus a load penalty per already-assigned
    order, so busy riders are only chosen when they are much closer.
    Ties are broken by the lower rider ID.

    Args:
        order: The order needing a rider.

    Returns:
        The selected Rider.

    Raises:
        LookupError: If no rider exists in the system.
    """
    riders = get_value("riders", []) or []
    if not riders:
        raise LookupError("no riders available for assignment")

    def score(rider: Rider) -> tuple:
        distance = manhattan(rider.position, order.restaurant_pos)
        return (distance + LOAD_PENALTY * len(rider.orders), rider.rider_id)

    best = min(riders, key=score)
    logger.debug("Order %d assigned candidate rider %d", order.id, best.rider_id)
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        orders: All orders created during this session.
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self._orders: List[Order] = []

    @property
    def orders(self) -> List[Order]:
        """Return a copy of all orders created so far."""
        return list(self._orders)

    def create_order(self, coords: Sequence[int], start_time: int) -> Order:
        """Create and register an order from ``[rx, ry, cx, cy]``.

        Args:
            coords: Four integers (restaurant x, y, customer x, y).
            start_time: Current simulated tick.

        Returns:
            The newly created Order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        if len(coords) != 4:
            raise ValueError("order requires exactly 4 coordinates")
        order = Order((coords[0], coords[1]), (coords[2], coords[3]), start_time)
        self._orders.append(order)
        logger.info("Created order %d", order.id)
        return order

    def assign_order(self, order: Order) -> Optional[Rider]:
        """Assign ``order`` to the best rider.

        The order is appended to the rider's ``orders`` list; the rider
        transitions to the picking-up state on its next move.

        Args:
            order: An order with status "created".

        Returns:
            The rider that received the order.

        Raises:
            ValueError: If the order is not in the "created" state.
            LookupError: If no rider is available.
        """
        if order.status != "created":
            raise ValueError(f"order {order.id} cannot be assigned from status {order.status!r}")
        rider = find_best_rider_for_order(order)
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def active_orders(self) -> List[Order]:
        """Return orders that are assigned or in progress."""
        return [o for o in self._orders if o.status in ("assigned", "in_progress")]

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [o for o in self._orders if o.status == "completed"]

    def find_order(self, order_id: int) -> Optional[Order]:
        """Return the order with ``order_id`` or None."""
        for order in self._orders:
            if order.id == order_id:
                return order
        return None
