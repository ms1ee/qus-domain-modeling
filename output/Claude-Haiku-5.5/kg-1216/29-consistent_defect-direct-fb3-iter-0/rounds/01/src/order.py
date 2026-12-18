"""Order management: order creation, rider selection and assignment."""

import logging
import math

import globalvar
from order_model import Order, ORDER_PENDING

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the best rider for ``order``.

    Selection rule: the rider with the fewest current (non-completed) orders
    is chosen first; ties are broken by the Euclidean distance
    ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)`` and
    finally by rider ID.

    Args:
        order (Order): The order that needs a rider.

    Returns:
        Rider | None: The selected rider, or ``None`` if no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_key = None
    rx, ry = order.res_pos
    for rider in riders:
        load = len(rider.active_orders())
        distance = math.hypot(rider.x - rx, rider.y - ry)
        key = (load, distance, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks orders."""

    def create_order(self, res_pos, cus_pos):
        """Create an order and place it in the pending queue.

        Args:
            res_pos (sequence[int]): Restaurant ``(x, y)``.
            cus_pos (sequence[int]): Customer ``(x, y)``.

        Returns:
            Order: The newly created order.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        globalvar.get_value("pending_orders").append(order)
        return order

    def assign_order(self, order):
        """Assign a pending order to the best available rider.

        Args:
            order (Order): Pending order to assign.

        Returns:
            Rider | None: The rider receiving the order, or ``None`` when no
            rider is available (the order remains pending).
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order %d", order.id)
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        pending = globalvar.get_value("pending_orders")
        if order in pending:
            pending.remove(order)
        return rider

    def all_orders(self):
        """Return every order ever created, in creation order.

        Returns:
            list[Order]: Order history.
        """
        return list(globalvar.get_value("orders") or [])

    def pending_orders(self):
        """Return orders still waiting for a rider.

        Returns:
            list[Order]: Pending orders.
        """
        return [o for o in (globalvar.get_value("pending_orders") or [])
                if o.status == ORDER_PENDING]
