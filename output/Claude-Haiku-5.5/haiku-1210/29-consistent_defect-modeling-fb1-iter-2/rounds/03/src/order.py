"""Order management: creation, rider selection, assignment and tracking."""

from __future__ import annotations

import logging
import math

import globalvar
from order_model import STATUS_PENDING, Order
from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Rider | None:
    """Select the best rider for ``order`` using a distance-first strategy.

    Riders are ranked primarily by the Euclidean distance from the rider's
    current position to the restaurant:
    ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``.
    Ties are broken by the number of the rider's current (uncompleted)
    orders, so the less-loaded rider wins, and then by rider ID.

    Args:
        order: The order that needs a rider.

    Returns:
        The selected :class:`Rider`, or ``None`` if no riders exist.
    """
    riders: list[Rider] = globalvar.get_value("riders") or []
    if not riders:
        return None

    def ranking(rider: Rider) -> tuple[float, int, int]:
        distance = math.sqrt(
            (rider.x - order.restaurant_x) ** 2
            + (rider.y - order.restaurant_y) ** 2
        )
        return (distance, rider.active_order_count(), rider.rider_id)

    return min(riders, key=ranking)


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        system: Optional :class:`system.SystemManager` used for rider
            recruitment when orders are waiting.
    """

    def __init__(self, system=None) -> None:
        """Create the manager.

        Args:
            system: The system manager used to recruit riders on demand.
        """
        self.system = system

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order and store it in the global order list.

        Args:
            res_pos: ``[restaurant_x, restaurant_y]``.
            cus_pos: ``[customer_x, customer_y]``.

        Returns:
            The newly created pending :class:`Order`.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        orders: list[Order] = globalvar.get_value("orders")
        orders.append(order)
        logger.info("Order %d created", order.id)
        return order

    def assign_order(self, order: Order) -> Rider | None:
        """Assign a pending order to the best available rider.

        Args:
            order: A pending order.

        Returns:
            The rider the order was assigned to, or ``None`` if no rider is
            available.

        Raises:
            ValueError: If the order is not pending.
        """
        if order.status != STATUS_PENDING:
            raise ValueError(f"Order {order.id} is not pending.")
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def dispatch_pending(self) -> list[tuple[Order, Rider]]:
        """Try to assign every pending order, recruiting riders as needed.

        Returns:
            A list of ``(order, rider)`` pairs that were assigned.
        """
        assignments: list[tuple[Order, Rider]] = []
        for order in self.pending_orders():
            if self.system is not None:
                self.system.recruit_if_needed()
            rider = self.assign_order(order)
            if rider is not None:
                assignments.append((order, rider))
        return assignments

    @staticmethod
    def all_orders() -> list[Order]:
        """Return every order ever created (copy of the global list)."""
        return list(globalvar.get_value("orders") or [])

    @classmethod
    def pending_orders(cls) -> list[Order]:
        """Return orders waiting for a rider."""
        return [o for o in cls.all_orders() if o.status == STATUS_PENDING]

    @classmethod
    def active_orders(cls) -> list[Order]:
        """Return orders that are assigned but not yet completed."""
        return [o for o in cls.all_orders() if o.is_active]

    @classmethod
    def completed_orders(cls) -> list[Order]:
        """Return orders that have been delivered."""
        return [o for o in cls.all_orders() if o.status == "completed"]
