"""Order management: creation, assignment and rider selection."""

import logging
import math
from typing import TYPE_CHECKING, List, Sequence

from globalvar import get_value
from order_model import STATUS_COMPLETED, STATUS_PENDING, Order

if TYPE_CHECKING:  # pragma: no cover
    from rider import Rider

logger = logging.getLogger(__name__)


class OrderManager:
    """Creates, tracks and assigns orders.

    Attributes:
        orders: All orders created during the session (history included).
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.orders: List[Order] = []

    def create_order(
        self, res_pos: Sequence[int], cus_pos: Sequence[int]
    ) -> Order:
        """Create and store a new pending order.

        Args:
            res_pos: Restaurant coordinates (0-800).
            cus_pos: Customer coordinates (0-800).

        Returns:
            The newly created Order.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("order %s created", order.id)
        return order

    def pending_orders(self) -> List[Order]:
        """Return orders waiting for assignment, oldest first."""
        return [o for o in self.orders if o.status == STATUS_PENDING]

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [o for o in self.orders if o.status != STATUS_COMPLETED]

    def completed_orders(self) -> List[Order]:
        """Return delivered orders."""
        return [o for o in self.orders if o.status == STATUS_COMPLETED]

    def assign(self, order: Order, rider: "Rider") -> None:
        """Assign ``order`` to ``rider``.

        Args:
            order: The order to assign.
            rider: The rider receiving the order.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("order %s assigned to rider %s", order.id, rider.rider_id)


def find_best_rider_for_order(order: Order) -> "Rider":
    """Select the best rider for an order.

    The closest rider is chosen first, using the Euclidean distance
    ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)`` from the
    rider to the restaurant. Ties are broken by the rider with the fewest
    active orders.

    Args:
        order: The order needing a rider.

    Returns:
        The selected Rider.

    Raises:
        RuntimeError: If no riders exist.
    """
    riders = get_value("riders", []) or []
    if not riders:
        raise RuntimeError("no riders available for assignment")
    rx, ry = order.res_pos

    def sort_key(rider: "Rider") -> tuple:
        distance = math.sqrt((rider.x - rx) ** 2 + (rider.y - ry) ** 2)
        return distance, rider.active_order_count()

    return min(riders, key=sort_key)
