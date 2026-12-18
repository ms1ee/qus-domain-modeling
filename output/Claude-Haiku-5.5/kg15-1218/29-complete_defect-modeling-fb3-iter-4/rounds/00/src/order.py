"""Order management: rider assignment and order bookkeeping.

Assignment strategy: the closest rider (Manhattan distance to the restaurant)
is chosen. A load penalty per already-assigned order spreads work across
riders so that a single rider does not monopolize deliveries.
"""

import logging
from typing import TYPE_CHECKING, List, Optional

import globalvar
import grid
from order_model import Order, STATUS_COMPLETED

if TYPE_CHECKING:  # pragma: no cover
    from rider import Rider

logger = logging.getLogger(__name__)

DEFAULT_LOAD_PENALTY = 200


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Choose the best rider for ``order`` using distance-first assignment.

    The score of each rider is its Manhattan distance to the restaurant plus
    a penalty per order already assigned to it. The lowest score wins; ties
    go to the earlier rider in the list.

    Args:
        order: The order that needs a rider.

    Returns:
        The selected ``Rider``, or ``None`` when no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    config = globalvar.get_value("config") or {}
    penalty = int(config.get("load_penalty", DEFAULT_LOAD_PENALTY))

    best: Optional["Rider"] = None
    best_score: Optional[int] = None
    for rider in riders:
        distance = grid.manhattan(rider.position(), order.res_pos)
        score = distance + len(rider.orders) * penalty
        if best is None or score < best_score:
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates, assigns and tracks orders."""

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.order_list: List[Order] = []

    def create_order(self, res_pos, cus_pos, start_time: int = 0) -> Order:
        """Create an order and store it in the order list.

        Args:
            res_pos: Restaurant ``(x, y)`` in map units.
            cus_pos: Customer ``(x, y)`` in map units.
            start_time: Simulated tick of creation.

        Returns:
            The newly created ``Order``.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        order = Order(res_pos, cus_pos, start_time)
        self.order_list.append(order)
        logger.info("created order %s", order.id)
        return order

    def assign_order(self, order: Order) -> Optional["Rider"]:
        """Assign ``order`` to the best rider.

        The order is appended to ``rider.orders`` and the order records the
        rider identifier.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or ``None`` if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def remove_order(self, order: Order) -> None:
        """Remove an order from the manager (used when assignment fails).

        Args:
            order: Order to remove.
        """
        if order in self.order_list:
            self.order_list.remove(order)

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [o for o in self.order_list if o.status != STATUS_COMPLETED]

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [o for o in self.order_list if o.status == STATUS_COMPLETED]
