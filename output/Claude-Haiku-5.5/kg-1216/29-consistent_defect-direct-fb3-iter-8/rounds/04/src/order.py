"""Order management: creation, rider assignment, and dispatch of pending orders."""

import logging
import math
from typing import List, Optional, Sequence, Tuple

import globalvar
import system
from order_model import STATUS_CREATED, Order, validate_coordinates
from rider import Rider

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the rider that should receive ``order``.

    Selection rules:
        1. Prefer the rider with the fewest current (active) orders.
        2. Among equally loaded riders, prefer the closest one using the
           Euclidean distance ``sqrt((rx - ox)^2 + (ry - oy)^2)`` to the
           restaurant.

    Args:
        order: The order that needs a rider.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_list("riders")
    if not riders:
        return None
    res_x, res_y = order.res_pos

    def sort_key(rider: Rider) -> Tuple[int, float, int]:
        distance = math.sqrt((rider.x - res_x) ** 2 + (rider.y - res_y) ** 2)
        return rider.active_order_count(), distance, rider.rider_id

    return min(riders, key=sort_key)


class OrderManager:
    """Creates orders, assigns them to riders, and tracks pending orders.

    All state lives in the global store so the manager itself is stateless.
    """

    def create_order(self, coords: Sequence[int]) -> Order:
        """Create a new order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        The order is registered in the global order list and placed in the
        pending queue until a rider is assigned.

        Args:
            coords: Four integers in the range 0-1000.

        Returns:
            The created Order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        values = validate_coordinates(list(coords))
        order = Order(
            (values[0], values[1]),
            (values[2], values[3]),
            start_tick=system.get_tick(),
        )
        globalvar.get_list("orders").append(order)
        globalvar.get_list("pending_orders").append(order)
        logger.info("Order #%d created", order.id)
        return order

    def pending_orders(self) -> List[Order]:
        """Return the live list of orders waiting for a rider."""
        return globalvar.get_list("pending_orders")

    def all_orders(self) -> List[Order]:
        """Return all orders (active and completed) in creation order."""
        return globalvar.get_list("orders")

    def assign(self, order: Order, rider: Rider) -> None:
        """Assign ``order`` to ``rider`` by appending it to the rider's orders.

        Args:
            order: Order to assign.
            rider: Rider receiving the order.
        """
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        pending = self.pending_orders()
        if order in pending:
            pending.remove(order)
        logger.info("Order #%d assigned to R%d", order.id, rider.rider_id)

    def dispatch_pending(self) -> List[Tuple[Order, Rider]]:
        """Assign every pending order, recruiting riders when required.

        For each pending order: if the number of pending orders exceeds the
        number of idle riders, the system may recruit a new rider. The order is
        then assigned to the best rider.

        Returns:
            A list of ``(order, rider)`` pairs assigned during this call.
        """
        dispatched: List[Tuple[Order, Rider]] = []
        for order in list(self.pending_orders()):
            if order.status != STATUS_CREATED:
                continue
            system.maybe_recruit(len(self.pending_orders()))
            rider = find_best_rider_for_order(order)
            if rider is None:
                logger.warning("No rider available for order #%d", order.id)
                break
            self.assign(order, rider)
            dispatched.append((order, rider))
        return dispatched
