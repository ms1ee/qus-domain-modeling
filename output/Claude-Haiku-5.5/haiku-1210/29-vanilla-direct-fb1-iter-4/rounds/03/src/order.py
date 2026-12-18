"""Order assignment: closest-rider search and order bookkeeping."""

import logging
import math

import globalvar
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Find the rider closest to the order's restaurant.

    Distance is Euclidean: ``sqrt((rider_x - rx)^2 + (rider_y - ry)^2)``.
    Ties are broken by the lighter current load, then by rider ID, which
    keeps competing riders balanced.

    Args:
        order: Order whose ``res_pos`` is used as the pickup point.

    Returns:
        The selected Rider, or None when no riders exist.
    """
    riders = globalvar.get_value("riders", [])
    if not riders:
        return None
    rx, ry = order.res_pos
    return min(
        riders,
        key=lambda r: (
            math.hypot(r.x - rx, r.y - ry),
            len(r.orders),
            r.rider_id,
        ),
    )


class OrderManager:
    """Creates, assigns and inspects orders."""

    @staticmethod
    def create_order(res_pos, cus_pos):
        """Create an order from raw coordinates and register it globally.

        Args:
            res_pos: Restaurant ``(x, y)`` integers in 0-800.
            cus_pos: Customer ``(x, y)`` integers in 0-800.

        Returns:
            The newly created Order.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        logger.info("Order %s created: %s -> %s",
                    order.id, order.res_pos, order.cus_pos)
        return order

    @staticmethod
    def assign_order(order, rider):
        """Assign ``order`` to ``rider`` by appending it to the rider's list.

        Raises:
            ValueError: If the order is already assigned to this rider.
        """
        if any(o is order for o in rider.orders):
            raise ValueError(
                f"order {order.id} already assigned to rider {rider.rider_id}"
            )
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        rider.check_state()
        logger.info("Order %s assigned to rider %s",
                    order.id, rider.rider_id)

    @staticmethod
    def estimate_route(rider, order):
        """Return the planned points the rider follows to finish ``order``.

        The route covers the rider's current position, the stops of any
        orders queued ahead, and the restaurant and customer of ``order``.
        """
        stops = []
        for index, queued in enumerate(rider.orders):
            if index == 0 and rider.state == Order.DELIVERING:
                stops.append(queued.cus_pos)
            else:
                stops.extend([queued.res_pos, queued.cus_pos])
            if queued is order:
                break
        return PathPlanner.plan_multi_route(rider.position, stops)
