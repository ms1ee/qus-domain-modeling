"""Order management: creation, assignment, pending queue and completion."""

import logging
from typing import Any, List, Optional, Tuple

from globalvar import config_value, get_value
from order_model import STATUS_COMPLETED, Order

logger = logging.getLogger(__name__)

LOAD_PENALTY = 150  # distance-equivalent cost added per order already held


def _manhattan(a: Tuple[int, int], b: Tuple[int, int]) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def find_best_rider_for_order(order: Order) -> Optional[Any]:
    """Select the best rider for ``order``.

    Strategy: closest rider first. Each candidate is scored by its distance
    to the restaurant plus a load penalty per active order, so busy riders
    are only chosen when they are much closer. Riders already at the
    configured order limit are excluded.

    Args:
        order: The order that needs a rider.

    Returns:
        The selected :class:`rider.Rider`, or None when no rider can accept
        the order.
    """
    max_orders = int(config_value("max_orders_per_rider", 3))
    best = None
    best_key = None
    for rider in get_value("riders") or []:
        if len(rider.orders) >= max_orders:
            continue
        score = _manhattan((rider.x, rider.y), order.res_pos) + \
            LOAD_PENALTY * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best = rider
    return best


class OrderManager:
    """Coordinates order creation, assignment and completion.

    Attributes:
        system: The :class:`system.SystemManager` that owns funds and riders.
    """

    def __init__(self, system: Any) -> None:
        """Create a manager bound to ``system``.

        Args:
            system: A SystemManager instance.
        """
        self.system = system

    def create_order(self, restaurant: Tuple[int, int],
                     customer: Tuple[int, int]) -> Tuple[Order, bool]:
        """Create an order, collect its fee, recruit riders and assign it.

        Args:
            restaurant: ``(x, y)`` restaurant location (0-800).
            customer: ``(x, y)`` customer location (0-800).

        Returns:
            A tuple ``(order, new_rider_added)``.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        order = Order(restaurant, customer)
        get_value("orders").append(order)
        get_value("pending_orders").append(order)
        self.system.add_funds(int(config_value("order_fee", 100)))
        recruited = self.system.check_recruitment()
        self.assign_pending()
        logger.info("Order %d created (recruited %d rider(s))", order.id, recruited)
        return order, recruited > 0

    def try_assign(self, order: Order) -> Optional[Any]:
        """Try to assign ``order`` to the best available rider.

        Returns:
            The rider that accepted the order, or None if the order stays
            pending.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            if order not in get_value("pending_orders"):
                get_value("pending_orders").append(order)
            return None
        pending = get_value("pending_orders")
        if order in pending:
            pending.remove(order)
        rider.add_order(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def assign_pending(self) -> int:
        """Attempt to assign every pending order, in arrival order.

        Returns:
            The number of orders that were assigned.
        """
        assigned = 0
        for order in list(get_value("pending_orders") or []):
            if order.status == STATUS_COMPLETED:
                continue
            if self.try_assign(order) is not None:
                assigned += 1
        return assigned

    def run_until_complete(self, order: Order, max_ticks: Optional[int] = None) -> bool:
        """Advance the simulation until ``order`` is delivered.

        Args:
            order: The order to follow.
            max_ticks: Safety limit on ticks; defaults to configuration.

        Returns:
            True when the order was delivered within the limit.
        """
        limit = max_ticks if max_ticks is not None else \
            int(config_value("max_ticks_per_order", 5000))
        ticks = 0
        while order.status != STATUS_COMPLETED and ticks < limit:
            if order.rider_id is None:
                if not get_value("riders"):
                    return False
                self.assign_pending()
            self.system.tick()
            ticks += 1
        return order.status == STATUS_COMPLETED

    def get_all_orders(self) -> List[Order]:
        """Return every order created in this session."""
        return list(get_value("orders") or [])
