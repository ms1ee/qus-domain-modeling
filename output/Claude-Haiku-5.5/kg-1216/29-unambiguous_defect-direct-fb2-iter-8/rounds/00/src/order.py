"""Order creation, distance-first rider assignment and lifecycle management."""

import logging
import math

import globalvar
import system
from order_model import (
    Order,
    STATUS_COMPLETED,
    STATUS_REJECTED,
    manhattan,
    validate_coordinate,
)
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.order")

LOAD_PENALTY = 200
_planner = PathPlanner()


def _score(rider, order):
    """Score a candidate rider: lower is better.

    The score is the Manhattan distance from the rider to the restaurant
    plus a penalty per already-assigned order (load balancing).
    """
    return manhattan(rider.position, order.res_pos) + LOAD_PENALTY * len(rider.orders)


def find_best_rider_for_order(order):
    """Select the most suitable rider for an order.

    Strategy:
        1. Consider riders with spare capacity (distance-first, with a load
           penalty so that work is balanced among riders).
        2. If none has capacity, recruit a new rider when funds allow.
        3. If recruitment is impossible, queue the order with the least
           loaded existing rider.

    Args:
        order: The Order to be assigned.

    Returns:
        The selected Rider.

    Raises:
        RuntimeError: If there are no riders and none can be recruited.
    """
    riders = globalvar.get_value("riders") or []
    capacity = system.get_config("max_orders_per_rider")
    candidates = [r for r in riders if len(r.orders) < capacity]
    if not candidates:
        new_rider = system.recruit_rider()
        if new_rider is not None:
            logger.info("recruited rider %s for order %s", new_rider.rider_id, order.id)
            candidates = [new_rider]
    if not candidates:
        if not riders:
            raise RuntimeError(
                "No rider available and recruitment is not possible (insufficient funds).")
        return min(riders, key=lambda r: (len(r.orders), manhattan(r.position, order.res_pos)))
    return min(candidates, key=lambda r: _score(r, order))


class OrderManager:
    """Creates, assigns and reports on delivery orders."""

    def create_order(self, res_pos, cus_pos):
        """Validate input coordinates, create an order and register it.

        Args:
            res_pos: (x, y) restaurant input coordinates (0-800).
            cus_pos: (x, y) customer input coordinates (0-800).

        Returns:
            The created Order.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        for value in (*res_pos, *cus_pos):
            validate_coordinate(value)
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        logger.info("created order %s", order.id)
        return order

    def submit_order(self, res_pos, cus_pos):
        """Create an order, assign it to the best rider and plan its route.

        Args:
            res_pos: (x, y) restaurant input coordinates.
            cus_pos: (x, y) customer input coordinates.

        Returns:
            Dictionary with keys: order_id, restaurant, customer, new_rider,
            rider_id, rider_speed, route, eta_ticks, funds.

        Raises:
            RuntimeError: If no rider can serve the order.
        """
        order = self.create_order(res_pos, cus_pos)
        riders_before = len(globalvar.get_value("riders") or [])
        try:
            rider = find_best_rider_for_order(order)
        except RuntimeError:
            order.status = STATUS_REJECTED
            raise
        order.assign_to(rider.rider_id)
        new_rider = len(globalvar.get_value("riders") or []) > riders_before
        route = _planner.plan_multi(rider.position, [order.res_pos, order.cus_pos])
        speed = max(rider.speed, 1)
        return {
            "order_id": order.id,
            "restaurant": order.res_pos,
            "customer": order.cus_pos,
            "new_rider": new_rider,
            "rider_id": rider.rider_id,
            "rider_speed": rider.speed,
            "route": route,
            "eta_ticks": math.ceil(len(route) / speed),
            "funds": globalvar.get_value("funds"),
        }

    def all_orders(self):
        """Return every order created so far."""
        return list(globalvar.get_value("orders") or [])

    def active_orders(self):
        """Return orders that are neither completed nor rejected."""
        return [o for o in self.all_orders()
                if o.status not in (STATUS_COMPLETED, STATUS_REJECTED)]

    def completed_orders(self):
        """Return orders that have been delivered."""
        return [o for o in self.all_orders() if o.status == STATUS_COMPLETED]
