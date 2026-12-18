"""Order assignment: closest-rider selection with load balancing and order management."""

import logging
from typing import TYPE_CHECKING, List, Optional

import globalvar
from order_model import Order, manhattan

if TYPE_CHECKING:  # pragma: no cover - typing only
    from rider import Rider

logger = logging.getLogger(__name__)

LOAD_PENALTY = 150          # extra distance-equivalent cost per already-assigned order
MAX_ORDERS_PER_RIDER = 3    # riders at this load are not offered new orders


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the best rider for an order.

    The strategy is distance-first (closest rider to the restaurant), with a
    load penalty so that busy riders are only chosen when they are clearly
    closer. Ties are broken by the lower rider ID.

    Args:
        order: Order that needs a rider.

    Returns:
        The selected rider, or None if no rider can accept the order.
    """
    best: Optional["Rider"] = None
    best_score = 0
    for rider in globalvar.get_value("riders", []) or []:
        load = len(rider.orders)
        if load >= MAX_ORDERS_PER_RIDER:
            continue
        score = manhattan(rider.position, order.restaurant_pos) + LOAD_PENALTY * load
        if (
            best is None
            or score < best_score
            or (score == best_score and rider.rider_id < best.rider_id)
        ):
            best, best_score = rider, score
    return best


class OrderManager:
    """Creates, assigns and tracks orders for the whole system.

    The order history is stored in the global key ``orders``.
    """

    @property
    def order_counter(self) -> int:
        """Last issued order ID."""
        return int(globalvar.get_value("order_counter", 0))

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order and add it to the history.

        Args:
            res_pos: ``(restaurant_x, restaurant_y)`` integers in 0..800.
            cus_pos: ``(customer_x, customer_y)`` integers in 0..800.

        Returns:
            The newly created order.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        logger.info("Created order %d", order.id)
        return order

    def assign_order(self, order: Order) -> Optional["Rider"]:
        """Assign an order to the best rider.

        The order is appended to ``rider.orders``; the rider then transitions
        from idle to picking up on its next tick.

        Args:
            order: Order in the "created" state.

        Returns:
            The assigned rider, or None if no rider is available (the order is
            then marked "rejected").

        Raises:
            ValueError: If the order is not in the "created" state.
        """
        if order.status != "created":
            raise ValueError(f"order {order.id} is already {order.status}")
        rider = find_best_rider_for_order(order)
        if rider is None:
            order.status = "rejected"
            logger.warning("No rider available for order %d", order.id)
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def all_orders(self) -> List[Order]:
        """Return a copy of the full order history."""
        return list(globalvar.get_value("orders", []) or [])

    def active_orders(self) -> List[Order]:
        """Return orders that are neither completed nor rejected."""
        return [o for o in self.all_orders() if o.status not in ("completed", "rejected")]

    def completed_orders(self) -> List[Order]:
        """Return completed orders."""
        return [o for o in self.all_orders() if o.status == "completed"]
