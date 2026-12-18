"""Order assignment: rider selection, recruitment trigger and dispatch."""

import logging
from typing import List, Tuple

from globalvar import get_value, set_value
from order_model import (
    STATUS_ASSIGNED,
    STATUS_CANCELLED,
    STATUS_COMPLETED,
    Order,
)
from path_planner import manhattan
from rider import Rider
from system import SystemManager

logger = logging.getLogger(__name__)

LOAD_PENALTY = 150
BUSY_THRESHOLD = 2


def find_best_rider_for_order(order: Order) -> Rider:
    """Select the most suitable rider for ``order``.

    The score is distance-first: the Manhattan distance from the rider to
    the restaurant plus a penalty per already-assigned order (load
    balancing). Ties are broken by the lower rider ID.

    Args:
        order: The order to be assigned.

    Returns:
        The chosen :class:`Rider`, or None if no riders are registered.
    """
    riders = get_value("riders", []) or []
    if not riders:
        return None  # type: ignore[return-value]

    def score(rider: Rider) -> Tuple[int, int]:
        distance = manhattan(rider.position, order.res_point)
        return (distance + LOAD_PENALTY * len(rider.orders), rider.rider_id)

    return min(riders, key=score)


class OrderManager:
    """Creates, assigns and tracks orders."""

    def __init__(self, system: SystemManager) -> None:
        """Bind the manager to the system state.

        Args:
            system: The :class:`SystemManager` providing funds and recruitment.
        """
        self._system = system

    @staticmethod
    def all_orders() -> List[Order]:
        """Return every order created in this session."""
        return list(get_value("orders", []) or [])

    def active_orders(self) -> List[Order]:
        """Return orders that are neither completed nor cancelled."""
        return [
            o for o in self.all_orders()
            if o.status not in (STATUS_COMPLETED, STATUS_CANCELLED)
        ]

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order and register it in the global order list.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            The created :class:`Order`.
        """
        order = Order(res_pos, cus_pos)
        get_value("orders", []).append(order)
        return order

    def cancel_order(self, order: Order) -> None:
        """Mark an order as cancelled and remove it from the order list."""
        order.status = STATUS_CANCELLED
        orders = get_value("orders", [])
        if order in orders:
            orders.remove(order)

    def assign_order(self, order: Order) -> Tuple[Rider, bool]:
        """Assign an order to the best rider, recruiting when required.

        Recruitment is triggered when no rider exists or the best candidate
        already carries ``BUSY_THRESHOLD`` orders, provided funds allow it.

        Args:
            order: The order to assign.

        Returns:
            Tuple of (assigned rider, whether a new rider was recruited).

        Raises:
            RuntimeError: If no rider can be found or recruited.
        """
        new_rider_added = False
        best = find_best_rider_for_order(order)
        needs_help = best is None or len(best.orders) >= BUSY_THRESHOLD
        if needs_help and self._system.can_recruit():
            recruited = self._system.recruit_rider()
            if recruited is not None:
                new_rider_added = True
                best = find_best_rider_for_order(order)
        if best is None:
            raise RuntimeError("no rider available and recruitment is not possible")
        order.assign_to(best.rider_id)
        return best, new_rider_added

    def dispatch(self, res_pos, cus_pos) -> Tuple[Order, Rider, bool]:
        """Create an order and assign it in one step.

        Args:
            res_pos: Restaurant ``(x, y)`` (0-800).
            cus_pos: Customer ``(x, y)`` (0-800).

        Returns:
            Tuple of (order, assigned rider, whether a rider was recruited).

        Raises:
            RuntimeError: If the order cannot be assigned. The order is
                cancelled and removed in that case.
        """
        order = self.create_order(res_pos, cus_pos)
        try:
            rider, new_added = self.assign_order(order)
        except Exception:
            self.cancel_order(order)
            raise
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return order, rider, new_added
