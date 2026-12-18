"""Order assignment: best-rider selection, recruitment and order submission."""

import logging
import math

import globalvar
from config import LOAD_PENALTY
from grid import manhattan
from order_model import Order
from path_planner import PathPlanner
from rider import STATE_IDLE, Rider

logger = logging.getLogger("dispatch.order")


class NoRiderAvailableError(RuntimeError):
    """Raised when no rider can be found or recruited for an order."""


def _riders_list():
    """Return the rider list from globalvar, creating it when missing."""
    riders = globalvar.get_value("riders")
    if riders is None:
        riders = []
        globalvar.set_value("riders", riders)
    return riders


def _orders_list():
    """Return the order history list from globalvar, creating it when missing."""
    orders = globalvar.get_value("orders")
    if orders is None:
        orders = []
        globalvar.set_value("orders", orders)
    return orders


def _assignment_score(rider, order):
    """Score a rider for an order; lower is better.

    The score is the distance from the rider to the restaurant plus a load
    penalty per already-assigned order. This favours the nearest rider while
    balancing load between riders.
    """
    distance = manhattan(rider.position(), order.res_pos)
    return distance + LOAD_PENALTY * len(rider.orders)


def find_best_rider_for_order(order):
    """Select the best rider for ``order``, recruiting one when necessary.

    Strategy:
        1. If no rider is idle and recruitment is affordable, recruit one.
        2. Choose the rider with the lowest assignment score.

    Args:
        order: The ``Order`` to be assigned.

    Returns:
        The selected ``Rider``.

    Raises:
        NoRiderAvailableError: If there is no rider and none can be recruited.
    """
    system = globalvar.get_value("system")
    riders = _riders_list()
    has_idle = any(r.state == STATE_IDLE and not r.orders for r in riders)

    if system is not None:
        if not has_idle and system.can_recruit():
            new_rider = system.recruit_rider()
            if new_rider is not None:
                logger.info("recruited rider %d", new_rider.rider_id)
        riders = _riders_list()
    elif not riders:
        # Fallback when no system manager exists (for example in isolated use).
        riders.append(Rider(1))
        logger.info("fallback recruitment of rider 1")

    if not riders:
        raise NoRiderAvailableError(
            "no rider is available and recruitment is not possible"
        )
    return min(riders, key=lambda r: (_assignment_score(r, order), r.rider_id))


class OrderManager:
    """Creates orders, assigns them to riders and keeps the order history."""

    def submit(self, restaurant, customer):
        """Create an order, assign it to the best rider and return a summary.

        Args:
            restaurant: ``(x, y)`` restaurant coordinates (0..800).
            customer: ``(x, y)`` customer coordinates (0..800).

        Returns:
            Dictionary with keys ``order_id``, ``restaurant``, ``customer``,
            ``new_rider``, ``rider_id``, ``speed``, ``state``, ``route``,
            ``route_length``, ``eta_ticks``.

        Raises:
            ValueError: If the coordinates are invalid.
            NoRiderAvailableError: If no rider can serve the order.
        """
        riders_before = len(_riders_list())
        order = Order(restaurant, customer)
        rider = find_best_rider_for_order(order)
        new_rider = len(_riders_list()) > riders_before

        route = PathPlanner.multi_destination_route(
            rider.position(), [order.res_pos, order.cus_pos]
        )
        length = PathPlanner.route_length(route)
        eta = math.ceil(length / rider.speed) if rider.speed > 0 else None

        order.assign_to(rider.rider_id, rider.speed)
        rider.orders.append(order)
        _orders_list().append(order)
        logger.info(
            "order %d assigned to rider %d", order.id, rider.rider_id
        )
        return {
            "order_id": order.id,
            "restaurant": order.res_pos,
            "customer": order.cus_pos,
            "new_rider": new_rider,
            "rider_id": rider.rider_id,
            "speed": rider.speed,
            "state": rider.state,
            "route": route,
            "route_length": length,
            "eta_ticks": eta,
        }

    @staticmethod
    def active_orders():
        """Return all orders that have not been completed yet."""
        return [o for o in _orders_list() if not o.is_completed]

    @staticmethod
    def all_orders():
        """Return every order in the history."""
        return list(_orders_list())
