"""Order management: rider selection, order creation and assignment.

The assignment strategy is distance-first: the rider closest to the
restaurant (Euclidean distance) receives the order; ties are broken by the
number of active orders (fewest first) and then by rider ID.
"""

import logging
import math
from typing import Any, Dict, List, Optional, Sequence

import globalvar
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)


class OrderError(Exception):
    """Raised when an order cannot be created or assigned."""


def _euclidean(a: Sequence[int], b: Sequence[int]) -> float:
    """Return the Euclidean distance between two points."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for ``order``.

    Selection key (ascending): distance from rider to restaurant, number of
    active orders, rider ID.

    Args:
        order: The order to be assigned.

    Returns:
        The chosen ``Rider``, or None if no riders exist.
    """
    riders: List[Rider] = globalvar.get_value("riders") or []
    best: Optional[Rider] = None
    best_key = None
    for rider in riders:
        key = (
            round(_euclidean(rider.position, order.res_pos), 6),
            len(rider.active_orders()),
            rider.rider_id,
        )
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks delivery orders.

    Attributes:
        system: The ``SystemManager`` used for rider recruitment.
    """

    def __init__(self, system: Any) -> None:
        """Create the manager.

        Args:
            system: A ``SystemManager`` instance.
        """
        self.system = system

    @property
    def orders(self) -> List[Order]:
        """All orders created during this run."""
        return globalvar.get_value("orders")

    def create_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Dict[str, Any]:
        """Create an order, recruit a rider if needed and assign the order.

        Args:
            res_pos: Restaurant ``(x, y)`` input.
            cus_pos: Customer ``(x, y)`` input.

        Returns:
            Dictionary with keys ``order`` (Order), ``rider`` (Rider) and
            ``new_rider`` (bool).

        Raises:
            OrderError: If no rider is available and none can be recruited.
        """
        tick = int(globalvar.get_value("tick", 0) or 0)
        order = Order(res_pos, cus_pos, created_tick=tick)
        self.orders.append(order)
        try:
            new_rider = self.system.try_recruit(self._pending_count()) is not None
            rider = find_best_rider_for_order(order)
            if rider is None:
                raise OrderError(
                    "No rider available and insufficient funds to recruit one."
                )
        except Exception:
            # Roll back so that the rejected order does not linger.
            if order in self.orders:
                self.orders.remove(order)
            raise

        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return {"order": order, "rider": rider, "new_rider": new_rider}

    def active_orders(self) -> List[Order]:
        """Return orders that are assigned but not yet completed."""
        return [order for order in self.orders if order.is_active]

    def completed_orders(self) -> List[Order]:
        """Return delivered orders."""
        return [order for order in self.orders if order.status == Order.COMPLETED]

    def all_orders(self) -> List[Order]:
        """Return every order in creation order."""
        return list(self.orders)

    def _pending_count(self) -> int:
        """Return the number of orders still waiting for assignment."""
        return sum(1 for order in self.orders if order.status == Order.PENDING)
