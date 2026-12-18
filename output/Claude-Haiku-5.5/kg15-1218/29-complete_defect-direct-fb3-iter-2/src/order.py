"""Order management: best-rider search, assignment and completion tracking."""

import logging
from typing import Any, Dict, List, Optional

import globalvar
from order_model import (
    ORDER_STATUS_COMPLETED,
    ORDER_STATUS_PENDING,
    Order,
)
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)

# Penalty per already-queued order, used for load balancing.
LOAD_PENALTY = 200


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the most suitable rider for an order.

    Strategy: closest rider first. Each candidate is scored by its Manhattan
    distance to the restaurant plus a load penalty for every order already
    queued on it, so busy riders are not overloaded. Ties prefer idle riders,
    then lower rider IDs.

    Args:
        order: The order that needs a rider.

    Returns:
        The best rider, or ``None`` if no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    best: Optional[Rider] = None
    best_key = None
    for rider in riders:
        distance = rider.distance_to(order.res_pos)
        key = (
            distance + LOAD_PENALTY * len(rider.orders),
            0 if rider.state == STATE_IDLE else 1,
            rider.rider_id,
        )
        if best_key is None or key < best_key:
            best_key = key
            best = rider
    return best


class OrderManager:
    """Creates, assigns and tracks delivery orders.

    The order history is kept in the global ``orders`` list so that it is
    shared with the rest of the system.
    """

    @staticmethod
    def _all_orders() -> List[Order]:
        """Return the global order list, creating it if necessary."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    def create_order(self, res_pos: Any, cus_pos: Any) -> Order:
        """Create a new pending order and store it in the history.

        Args:
            res_pos: Restaurant raw coordinates ``(x, y)``.
            cus_pos: Customer raw coordinates ``(x, y)``.

        Returns:
            The newly created order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        self._all_orders().append(order)
        logger.info("order=%s created restaurant=%s customer=%s",
                    order.id, order.restaurant_raw, order.customer_raw)
        return order

    def assign_order(self, order: Order) -> Optional[Rider]:
        """Assign an order to the best rider.

        Args:
            order: Pending order to assign.

        Returns:
            The rider that received the order, or ``None`` if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("no rider available for order=%s", order.id)
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("order=%s assigned to rider=%s", order.id, rider.rider_id)
        return rider

    def assign_pending(self) -> int:
        """Try to assign every pending order.

        Returns:
            Number of orders that were newly assigned.
        """
        count = 0
        for order in self._all_orders():
            if order.status == ORDER_STATUS_PENDING:
                if self.assign_order(order) is not None:
                    count += 1
        return count

    def find_order(self, order_id: int) -> Optional[Order]:
        """Return the order with ``order_id`` or ``None``."""
        for order in self._all_orders():
            if order.id == order_id:
                return order
        return None

    def get_orders(self) -> List[Order]:
        """Return a copy of the full order history."""
        return list(self._all_orders())

    def completed_orders(self) -> List[Order]:
        """Return all completed orders."""
        return [o for o in self._all_orders() if o.status == ORDER_STATUS_COMPLETED]

    def pending_orders(self) -> List[Order]:
        """Return orders that have not yet been assigned."""
        return [o for o in self._all_orders() if o.status == ORDER_STATUS_PENDING]

    def statistics(self) -> Dict[str, Any]:
        """Return aggregate delivery statistics.

        Returns:
            Dictionary with counts, average time taken and average efficiency.
        """
        completed = self.completed_orders()
        times = [o.time_taken() for o in completed if o.time_taken() is not None]
        effs = [o.efficiency() for o in completed if o.efficiency() is not None]
        return {
            "total": len(self._all_orders()),
            "completed": len(completed),
            "pending": len(self.pending_orders()),
            "avg_time": round(sum(times) / len(times), 2) if times else None,
            "avg_efficiency": round(sum(effs) / len(effs), 2) if effs else None,
        }
