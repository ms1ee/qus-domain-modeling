"""Order management: creation, rider assignment and pending dispatch."""

import logging
import math
from typing import TYPE_CHECKING, List, Optional

import globalvar
from order_model import Order

if TYPE_CHECKING:  # pragma: no cover - typing only
    from rider import Rider

logger = logging.getLogger(__name__)


def _rider_load(rider: "Rider") -> int:
    """Number of unfinished orders held by ``rider``."""
    return sum(1 for o in rider.orders if o.status != Order.STATUS_COMPLETED)


def find_best_rider_for_order(order: Order) -> "Rider":
    """Choose the rider that should receive ``order``.

    The rider with the fewest unfinished orders is preferred. Ties are broken
    by the Euclidean distance from the rider to the restaurant
    (``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``) and
    finally by rider ID.

    Args:
        order: The order to be assigned.

    Returns:
        The chosen :class:`rider.Rider`, or ``None`` if no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return None
    rx, ry = order.res_pos

    def sort_key(rider: "Rider"):
        distance = math.hypot(rider.x - rx, rider.y - ry)
        return (_rider_load(rider), distance, rider.rider_id)

    return min(riders, key=sort_key)


class OrderManager:
    """Creates, assigns and tracks orders in the global order list."""

    @staticmethod
    def _now() -> int:
        """Current simulated tick."""
        return globalvar.get_value("time", 0)

    @property
    def orders(self) -> List[Order]:
        """All orders known to the system (including completed ones)."""
        return globalvar.get_value("orders", [])

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order and register it in the global order list.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            The newly created, pending :class:`Order`.
        """
        order = Order(res_pos, cus_pos, start_time=self._now())
        self.orders.append(order)
        logger.info("Created order %d", order.id)
        return order

    def assign_order(self, order: Order) -> Optional["Rider"]:
        """Assign ``order`` to the best rider.

        Args:
            order: A pending order.

        Returns:
            The rider that received the order, or ``None`` if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order %d", order.id)
            return None
        order.assign_to(rider.rider_id, time=self._now())
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def assign_pending(self) -> int:
        """Retry assignment for all pending orders.

        Returns:
            Number of orders successfully assigned.
        """
        count = 0
        for order in self.pending_orders():
            if self.assign_order(order) is not None:
                count += 1
        return count

    def pending_orders(self) -> List[Order]:
        """Orders that have not yet been assigned to a rider."""
        return [o for o in self.orders if o.status == Order.STATUS_PENDING]

    def unfinished_orders(self) -> List[Order]:
        """Orders that are not yet completed."""
        return [o for o in self.orders if o.status != Order.STATUS_COMPLETED]

    def completed_orders(self) -> List[Order]:
        """Orders that have been delivered."""
        return [o for o in self.orders if o.status == Order.STATUS_COMPLETED]

    def find_order(self, order_id: int) -> Optional[Order]:
        """Return the order with ``order_id`` or ``None``."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None
