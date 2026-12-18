"""Order assignment: distance-first rider selection with load balancing."""

import logging

import globalvar
import system
from order_model import Order
from pathplanner import PathPlanner, MAP_SIZE

logger = logging.getLogger("dispatch.order")

LOAD_WEIGHT = 200


class OrderError(Exception):
    """Raised when an order cannot be created or assigned."""


def find_best_rider_for_order(order):
    """Select the best rider for an order.

    If no rider is idle, a new rider is recruited when funds and the rider cap
    allow it. Each candidate is scored by Manhattan distance from the rider to
    the restaurant plus a load penalty per assigned order, so the nearest and
    least-loaded rider wins (distance first, load balancing second).

    Args:
        order: The Order to be assigned.

    Returns:
        The selected Rider, or None if no rider is available.
    """
    riders = globalvar.get_value("riders", [])
    if not any(not rider.orders for rider in riders):
        system.recruit_rider()
        riders = globalvar.get_value("riders", [])

    best = None
    best_score = None
    for rider in riders:
        distance = PathPlanner.manhattan((rider.x, rider.y), order.res_pos)
        score = distance + LOAD_WEIGHT * len(rider.orders)
        if best is None or score < best_score:
            best = rider
            best_score = score
    return best


def _validate_position(pos):
    """Ensure a coordinate pair is integer-valued and in range."""
    if len(pos) != 2:
        raise OrderError(f"position must have two components, got {pos}")
    for value in pos:
        if not isinstance(value, int) or not 0 <= value <= MAP_SIZE:
            raise OrderError(f"coordinate {value} must be an integer in 0-{MAP_SIZE}")


class OrderManager:
    """Creates orders, assigns them to riders, and tracks all orders."""

    def create_order(self, res_pos, cus_pos):
        """Create an order, assign it to the best rider and return the result.

        Args:
            res_pos: Restaurant (x, y) integers in 0-800.
            cus_pos: Customer (x, y) integers in 0-800.

        Returns:
            Tuple (order, rider, new_rider_added).

        Raises:
            OrderError: If inputs are invalid or no rider can serve the order.
        """
        _validate_position(res_pos)
        _validate_position(cus_pos)
        before = len(globalvar.get_value("riders", []))
        order = Order(res_pos, cus_pos)
        rider = find_best_rider_for_order(order)
        if rider is None:
            raise OrderError("no rider available and none can be recruited (funds or rider cap)")
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        globalvar.get_value("orders", []).append(order)
        added = len(globalvar.get_value("riders", [])) > before
        logger.info("order %s assigned to rider %s", order.id, rider.rider_id)
        return order, rider, added

    def all_orders(self):
        """Return every order created in this session."""
        return list(globalvar.get_value("orders", []))

    def active_orders(self):
        """Return orders that are not yet completed."""
        return [o for o in self.all_orders() if o.status != "completed"]
