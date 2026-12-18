"""Order management: creation, rider assignment and completion bookkeeping."""

import logging
from typing import List, Optional, Tuple

import constants as c
import globalvar
import system
from order_model import Order
from path_planner import PathPlanner
from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the rider that should serve ``order``.

    Strategy (distance-first): the rider whose current position is closest
    to the restaurant by Euclidean distance
    ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)`` wins.
    Ties are broken by the fewest active orders, then by rider id.

    Args:
        order: The order to be assigned.

    Returns:
        The chosen Rider, or None when no rider exists.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return None
    return min(
        riders,
        key=lambda r: (
            PathPlanner.euclidean(r.position, order.res_pos),
            len(r.active_orders()),
            r.rider_id,
        ),
    )


class OrderManager:
    """Creates, assigns and tracks delivery orders."""

    # Views ----------------------------------------------------------------
    def all_orders(self) -> List[Order]:
        """Return every order ever created (delivery history included)."""
        return globalvar.get_value("orders", [])

    def pending_orders(self) -> List[Order]:
        """Return orders waiting for a rider."""
        return globalvar.get_value("pending_orders", [])

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [o for o in self.all_orders() if o.status != c.ORDER_COMPLETED]

    def completed_orders(self) -> List[Order]:
        """Return completed orders."""
        return [o for o in self.all_orders() if o.status == c.ORDER_COMPLETED]

    # Lifecycle ------------------------------------------------------------
    def create_order(self, restaurant_pos, customer_pos) -> Order:
        """Create an order and register it as pending.

        Args:
            restaurant_pos: ``(restaurant_x, restaurant_y)``.
            customer_pos: ``(customer_x, customer_y)``.

        Returns:
            The new Order.
        """
        order = Order(restaurant_pos, customer_pos)
        self.all_orders().append(order)
        self.pending_orders().append(order)
        logger.info("Order %d created: %s -> %s", order.id, order.res_pos, order.cus_pos)
        return order

    def assign_order(self, order: Order) -> Optional[Rider]:
        """Assign ``order`` to the best rider, recruiting one if required.

        Returns:
            The rider that received the order, or None if no rider could be
            obtained (the order stays pending).
        """
        system.SystemManager().maybe_recruit(len(self.pending_orders()))
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("Order %d remains pending: no rider available", order.id)
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        pending = self.pending_orders()
        if order in pending:
            pending.remove(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def dispatch_pending(self) -> List[Tuple[int, int]]:
        """Try to assign every pending order.

        Returns:
            List of ``(order_id, rider_id)`` pairs that were dispatched.
        """
        dispatched: List[Tuple[int, int]] = []
        for order in list(self.pending_orders()):
            rider = self.assign_order(order)
            if rider is None:
                break
            dispatched.append((order.id, rider.rider_id))
        return dispatched
