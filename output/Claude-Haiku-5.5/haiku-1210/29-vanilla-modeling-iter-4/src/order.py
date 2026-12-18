"""Order management: creation, assignment, queueing and archival.

Also provides the rider selection algorithm used for order assignment.
"""

import logging
import math
from typing import TYPE_CHECKING, List, Optional

import globalvar
from order_model import (
    STATUS_ASSIGNED,
    STATUS_COMPLETED,
    STATUS_CREATED,
    Order,
)

if TYPE_CHECKING:  # pragma: no cover
    from rider import Rider

logger = logging.getLogger("dispatch.order")

MAX_ORDERS_PER_RIDER = 3
LOAD_PENALTY = 100.0
PENDING_STATUSES = (STATUS_CREATED, STATUS_ASSIGNED)


def euclidean_distance(x1: float, y1: float, x2: float, y2: float) -> float:
    """Return ``sqrt((x1 - x2)^2 + (y1 - y2)^2)``."""
    return math.hypot(x1 - x2, y1 - y2)


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the best rider for an order.

    The primary criterion is the Euclidean distance from the rider's current
    position to the restaurant. A load penalty is added per already-assigned
    order so that busy riders are only chosen when they are much closer,
    which balances the load among riders. Riders at their order limit are
    skipped.

    Args:
        order: The order that needs a rider.

    Returns:
        The selected Rider, or None if no rider can accept the order.
    """
    riders = globalvar.get_value("riders", []) or []
    best = None
    best_score = None
    for rider in riders:
        if len(rider.orders) >= MAX_ORDERS_PER_RIDER:
            continue
        distance = euclidean_distance(
            rider.x, rider.y, order.restaurant_x, order.restaurant_y
        )
        score = distance + LOAD_PENALTY * len(rider.orders)
        if best_score is None or score < best_score:
            best = rider
            best_score = score
    return best


class OrderManager:
    """Owns all orders and handles their lifecycle bookkeeping.

    Attributes:
        orders: Orders that are not yet completed and archived.
        history: Completed orders kept for reporting.
    """

    def __init__(self) -> None:
        self.orders: List[Order] = []
        self.history: List[Order] = []

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create a new order and register it as active.

        Args:
            res_pos: Restaurant ``(x, y)`` raw coordinates (0-800).
            cus_pos: Customer ``(x, y)`` raw coordinates (0-800).

        Returns:
            The newly created Order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("Order #%d created", order.id)
        return order

    def assign_order(self, order: Order, rider: "Rider") -> None:
        """Attach an order to a rider by appending it to ``rider.orders``.

        Args:
            order: The order to assign.
            rider: The receiving rider.
        """
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order #%d assigned to rider #%d", order.id, rider.rider_id)

    def assign_best(self, order: Order) -> Optional["Rider"]:
        """Find the best rider and assign the order to it.

        Returns:
            The rider the order was assigned to, or None if none is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        self.assign_order(order, rider)
        return rider

    def pending_orders(self) -> List[Order]:
        """Return orders that have not yet been picked up."""
        return [o for o in self.orders if o.status in PENDING_STATUSES]

    def queued_orders(self) -> List[Order]:
        """Return orders that are still waiting for a rider."""
        return [o for o in self.orders if o.status == STATUS_CREATED]

    def archive_completed(self) -> int:
        """Move completed orders from the active list into history.

        Returns:
            The number of orders archived.
        """
        done = [o for o in self.orders if o.status == STATUS_COMPLETED]
        if done:
            self.orders = [o for o in self.orders if o.status != STATUS_COMPLETED]
            self.history.extend(done)
        return len(done)

    def all_orders(self) -> List[Order]:
        """Return archived and active orders ordered by identifier."""
        return sorted(self.history + self.orders, key=lambda o: o.id)
