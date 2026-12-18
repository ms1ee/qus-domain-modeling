"""Order creation, assignment and rider selection."""

import logging
from typing import List, Optional

import globalvar
from grid import euclidean, validate_coordinate
from order_model import Order
from rider import Rider

logger = logging.getLogger("dispatch.order")

MAX_ORDERS_PER_RIDER = 2


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Return the closest available rider for ``order``.

    Assignment is closest-first: riders are ranked by the Euclidean distance
    from their current position to the restaurant
    (``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``).
    The number of already-assigned orders is used only as a tie-breaker so
    that load is spread among equally close riders. Riders already carrying
    ``MAX_ORDERS_PER_RIDER`` orders are skipped.

    Args:
        order: The order needing a rider.

    Returns:
        The selected Rider, or None if no rider can accept the order.
    """
    riders = globalvar.get_value("riders") or []
    best: Optional[Rider] = None
    best_key = None
    for rider in riders:
        if len(rider.orders) >= MAX_ORDERS_PER_RIDER:
            continue
        distance = euclidean(rider.position, order.res_pos)
        key = (distance, len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates orders and assigns pending orders to riders."""

    def create_order(self, res_x: int, res_y: int, cus_x: int, cus_y: int) -> Order:
        """Validate coordinates, create an order and register it as pending.

        Args:
            res_x: Restaurant x coordinate (0-800).
            res_y: Restaurant y coordinate (0-800).
            cus_x: Customer x coordinate (0-800).
            cus_y: Customer y coordinate (0-800).

        Returns:
            The newly created Order.

        Raises:
            TypeError: If a coordinate is not an integer.
            ValueError: If a coordinate is outside 0-800.
        """
        rx = validate_coordinate(res_x, "restaurant_x")
        ry = validate_coordinate(res_y, "restaurant_y")
        cx = validate_coordinate(cus_x, "customer_x")
        cy = validate_coordinate(cus_y, "customer_y")
        order = Order((rx, ry), (cx, cy))
        globalvar.get_value("orders").append(order)
        globalvar.get_value("pending_orders").append(order)
        logger.info("Created order %s", order.id)
        return order

    def pending_orders(self) -> List[Order]:
        """Return a copy of the list of unassigned orders."""
        return list(globalvar.get_value("pending_orders") or [])

    def all_orders(self) -> List[Order]:
        """Return a copy of all orders created so far."""
        return list(globalvar.get_value("orders") or [])

    def assign_order(self, order: Order) -> Optional[Rider]:
        """Assign a single order to the best available rider.

        Returns:
            The rider that received the order, or None.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        pending = globalvar.get_value("pending_orders")
        if order in pending:
            pending.remove(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def assign_pending_orders(self) -> List[Order]:
        """Assign every pending order that currently has a suitable rider.

        Returns:
            The list of orders assigned during this call.
        """
        assigned: List[Order] = []
        for order in self.pending_orders():
            if self.assign_order(order) is not None:
                assigned.append(order)
        return assigned
