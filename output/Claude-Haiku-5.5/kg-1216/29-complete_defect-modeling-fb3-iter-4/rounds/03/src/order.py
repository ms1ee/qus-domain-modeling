"""Order management: creation, rider assignment and lookup.

``find_best_rider_for_order`` implements the distance-first strategy: the
closest rider to the restaurant wins, with a penalty for each order a rider
already carries so that load is balanced among competing riders.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, List, Optional, Sequence

import config
import globalvar
from order_model import Order

if TYPE_CHECKING:  # pragma: no cover - typing only
    from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the rider best suited to take ``order``.

    Score = Manhattan distance from the rider to the restaurant centre plus
    ``load_penalty`` for every order the rider already carries. Ties are
    broken by the lower rider ID.

    Args:
        order: The order needing a rider.

    Returns:
        The chosen :class:`Rider`, or ``None`` if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    penalty = int(config.SETTINGS["load_penalty"])
    best = None
    best_key = None
    rx, ry = order.res_center
    for rider in riders:
        distance = abs(rider.x - rx) + abs(rider.y - ry)
        score = distance + penalty * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and looks up orders."""

    def __init__(self) -> None:
        """Ensure the global order list exists."""
        if globalvar.get_value("orders") is None:
            globalvar.set_value("orders", [])

    @property
    def order_list(self) -> List[Order]:
        """All orders created so far (live list)."""
        return globalvar.get_value("orders")

    def create_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Order:
        """Create and register a new order.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            The newly created :class:`Order`.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        self.order_list.append(order)
        logger.info("Created order %s", order.id)
        return order

    def assign_order(self, order: Order) -> "Rider":
        """Assign ``order`` to the best rider by appending it to ``rider.orders``.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order.

        Raises:
            RuntimeError: If no rider is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            raise RuntimeError("no rider available to take the order")
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Assigned order %s to rider %s", order.id, rider.rider_id)
        return rider

    def get_order(self, order_id: int) -> Optional[Order]:
        """Return the order with ``order_id`` or ``None``."""
        for order in self.order_list:
            if order.id == order_id:
                return order
        return None

    def completed_orders(self) -> List[Order]:
        """Return all orders whose status is ``completed``."""
        return [o for o in self.order_list if o.status == "completed"]
