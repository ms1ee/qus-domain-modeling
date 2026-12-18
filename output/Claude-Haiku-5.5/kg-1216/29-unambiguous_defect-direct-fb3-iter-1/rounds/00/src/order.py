"""Order assignment: best-rider selection and the order submission workflow."""

import logging
import math

import globalvar
import settings
from order_model import Order, ORDER_CREATED
from rider import Rider, STATE_IDLE

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order):
    """Select the rider best suited to serve ``order``.

    The score is distance-first: the Manhattan distance from the rider's free
    point to the restaurant, plus ``LOAD_PENALTY`` per order the rider already
    carries. This favours nearby riders and balances the load between them.
    Ties are broken by the lower rider id.

    Args:
        order: Order to be assigned.

    Returns:
        Rider or None: the best rider, or None when no riders exist.
    """
    best_rider = None
    best_key = None
    for rider in globalvar.get_value("riders") or []:
        distance = abs(rider.free_point()[0] - order.res_pos[0]) + abs(
            rider.free_point()[1] - order.res_pos[1]
        )
        key = (distance + settings.LOAD_PENALTY * len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best_rider = rider
    return best_rider


class OrderManager:
    """Coordinates order creation, rider assignment and result reporting."""

    def __init__(self, system_manager):
        """Create the manager.

        Args:
            system_manager: SystemManager used for recruitment decisions.
        """
        self.system = system_manager

    def submit_order(self, restaurant_xy, customer_xy):
        """Create an order, recruit a rider if needed, and assign the order.

        Args:
            restaurant_xy: (x, y) restaurant location.
            customer_xy: (x, y) customer location.

        Returns:
            dict: keys "order_id", "restaurant", "customer", "new_rider",
            "rider_id", "speed", "distance", "eta_ticks", "route_start" and
            "route" (the planned intersections for this order).

        Raises:
            ValueError: for invalid coordinates.
            RuntimeError: when no rider exists and none can be recruited.
        """
        new_rider = False
        riders = globalvar.get_value("riders") or []
        if not any(r.state == STATE_IDLE for r in riders):
            if self.system.recruit_rider() is not None:
                new_rider = True
        if not (globalvar.get_value("riders") or []):
            raise RuntimeError(
                "no rider available and recruitment is not possible (funds=%s)" % self.system.funds
            )

        order = Order(restaurant_xy, customer_xy)
        try:
            rider = find_best_rider_for_order(order)
            if rider is None:
                raise RuntimeError("no rider available")
            route_start = rider.free_point()
            route_length_before = len(rider.route)
            order.assign_to(rider.rider_id)
        except Exception:
            orders = globalvar.get_value("orders") or []
            if order in orders and order.status == ORDER_CREATED:
                orders.remove(order)
            raise

        new_nodes = list(rider.route[route_length_before:])
        eta_ticks = math.ceil(rider.remaining_distance() / rider.speed)
        logger.info("Order %d -> rider #%d (new=%s)", order.id, rider.rider_id, new_rider)
        return {
            "order_id": order.id,
            "restaurant": order.res_pos,
            "customer": order.cus_pos,
            "new_rider": new_rider,
            "rider_id": rider.rider_id,
            "speed": rider.speed,
            "distance": order.distance,
            "eta_ticks": eta_ticks,
            "route_start": route_start,
            "route": new_nodes,
        }
