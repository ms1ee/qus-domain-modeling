"""Order management: creation, assignment and nearest-rider selection."""

import logging
import math

import globalvar
from order_model import Order, STATUS_PENDING
from rider import IDLE

logger = logging.getLogger("dispatch.order")


def _distance(ax, ay, bx, by):
    """Return the Euclidean distance between two points."""
    return math.hypot(ax - bx, ay - by)


def find_best_rider_for_order(order):
    """Choose the rider that should serve ``order``.

    Strategy: prefer idle riders (no assigned orders). If none are idle, use
    the riders with the fewest assigned orders for load balancing. Among the
    candidate pool, pick the rider with the smallest Euclidean distance to the
    restaurant: sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2).

    Args:
        order: Order to be assigned.

    Returns:
        Rider | None: The chosen rider, or None if there are no riders.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    idle = [r for r in riders if r.state == IDLE and not r.orders]
    if idle:
        pool = idle
    else:
        least_load = min(len(r.orders) for r in riders)
        pool = [r for r in riders if len(r.orders) == least_load]
    res_x, res_y = order.res_pos
    return min(
        pool,
        key=lambda r: (_distance(r.x, r.y, res_x, res_y), r.rider_id),
    )


class OrderManager:
    """Create, track and assign orders."""

    @staticmethod
    def all_orders():
        """Return the list of every order created so far."""
        return globalvar.get_value("orders")

    def create_order(self, res_pos, cus_pos):
        """Create a new pending order and store it.

        Args:
            res_pos: Raw restaurant (x, y).
            cus_pos: Raw customer (x, y).

        Returns:
            Order: The newly created order.
        """
        order = Order(res_pos, cus_pos,
                      created_tick=globalvar.get_value("tick", 0))
        self.all_orders().append(order)
        logger.info("Order #%s created", order.id)
        return order

    def pending_orders(self):
        """Return orders that have not yet been assigned to a rider."""
        return [o for o in self.all_orders() if o.status == STATUS_PENDING]

    def assign_order(self, order):
        """Assign an order to the best rider by appending it to rider.orders.

        Args:
            order: Pending order to assign.

        Returns:
            Rider | None: The rider that received the order, or None.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order #%s assigned to rider #%s", order.id, rider.rider_id)
        return rider
