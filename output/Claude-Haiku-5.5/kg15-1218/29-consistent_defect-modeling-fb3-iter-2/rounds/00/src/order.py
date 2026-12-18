"""Order management: rider selection, assignment and order bookkeeping."""

import logging
import math
from typing import List, Optional, Sequence

import globalvar
from order_model import Order
from rider import Rider

LOGGER = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the rider that should receive the order.

    Riders are ranked by the number of active orders (fewest first), then by
    Euclidean distance to the restaurant, then by rider id. Riders with the
    lightest load therefore get the order, and among equally loaded riders the
    closest one wins.

    Args:
        order: The order to assign.

    Returns:
        The chosen Rider, or None if there are no riders.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None

    def sort_key(rider: Rider):
        load = len(rider.active_orders())
        distance = math.hypot(rider.x - order.restaurant_x,
                              rider.y - order.restaurant_y)
        return (load, distance, rider.rider_id)

    return min(riders, key=sort_key)


def assign_order_to_rider(order: Order, rider: Rider) -> None:
    """Attach an order to a rider's order list.

    Args:
        order: The order to attach.
        rider: The rider receiving the order.
    """
    rider.orders.append(order)
    order.assign_to(rider.rider_id)


class OrderManager:
    """Creates, assigns and tracks orders."""

    def __init__(self) -> None:
        """Create an empty order book and publish it globally."""
        self.orders: List[Order] = []
        globalvar.set_value("orders", self.orders)

    def create_order(self, restaurant: Sequence[int],
                     customer: Sequence[int]) -> Order:
        """Create an order from raw coordinates and store it.

        Args:
            restaurant: Restaurant coordinates ``(x, y)``.
            customer: Customer coordinates ``(x, y)``.

        Returns:
            The newly created Order.
        """
        order = Order(restaurant, customer)
        self.orders.append(order)
        LOGGER.info("Order %s created", order.id)
        return order

    def assign(self, order: Order) -> Optional[Rider]:
        """Assign an unassigned order to the best available rider.

        Args:
            order: The order to assign.

        Returns:
            The rider that received the order, or None if no rider exists.
        """
        if order.rider_id is not None:
            return None
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        assign_order_to_rider(order, rider)
        LOGGER.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def unassigned_orders(self) -> List[Order]:
        """Return orders that have not been given to a rider yet."""
        return [o for o in self.orders if o.status == "pending"]

    def awaiting_pickup(self) -> List[Order]:
        """Return orders not yet collected from the restaurant."""
        return [o for o in self.orders
                if not o.picked_up and o.status != "completed"]

    def completed_orders(self) -> List[Order]:
        """Return delivered orders."""
        return [o for o in self.orders if o.status == "completed"]

    def find_order(self, order_id: int) -> Optional[Order]:
        """Return the order with the given id, or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None
