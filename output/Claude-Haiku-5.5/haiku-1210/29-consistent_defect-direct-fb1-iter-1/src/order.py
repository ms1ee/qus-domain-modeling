"""Order assignment: rider selection and order lifecycle management."""

import logging
import math
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order_model import Order
from rider import Rider

logger = logging.getLogger("dispatch.order")


def euclidean(x1: float, y1: float, x2: float, y2: float) -> float:
    """Return the straight-line distance sqrt((x1-x2)^2 + (y1-y2)^2)."""
    return math.sqrt((x1 - x2) ** 2 + (y1 - y2) ** 2)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for an order.

    Assignment rule: the rider with the fewest current (active) orders is
    chosen. Ties are broken by the Euclidean distance to the restaurant, and
    then by rider ID.

    Args:
        order: Order that needs a rider.

    Returns:
        The selected Rider, or None if no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    best: Optional[Rider] = None
    best_key: Optional[Tuple[int, float, int]] = None
    rx, ry = order.res_pos
    for rider in riders:
        distance = euclidean(rider.x, rider.y, rx, ry)
        key = (len(rider.active_orders), distance, rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates, assigns and tracks orders."""

    def __init__(self, system: Any) -> None:
        """Create an order manager bound to a SystemManager.

        Args:
            system: SystemManager used for rider recruitment.
        """
        self.system = system

    @staticmethod
    def create_order(res_x: int, res_y: int, cus_x: int, cus_y: int) -> Order:
        """Create an order from four integer coordinates.

        Args:
            res_x: Restaurant x (0-1000).
            res_y: Restaurant y (0-1000).
            cus_x: Customer x (0-1000).
            cus_y: Customer y (0-1000).

        Returns:
            The new Order with grid-snapped locations.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        return Order((res_x, res_y), (cus_x, cus_y))

    @staticmethod
    def pending_count() -> int:
        """Return the number of orders waiting for a rider."""
        return len(globalvar.get_value("pending_orders") or [])

    def submit(self, order: Order) -> Dict[str, Any]:
        """Register a new order, recruit if needed and dispatch it.

        Args:
            order: The order to submit.

        Returns:
            Dict with keys "order", "new_rider" (Rider or None) and
            "rider" (the rider that accepted this order, or None).
        """
        orders = globalvar.get_value("orders")
        pending = globalvar.get_value("pending_orders")
        orders.append(order)
        pending.append(order)
        new_rider = self.system.try_recruit(len(pending))
        assigned = self.dispatch_pending()
        rider = next((r for o, r in assigned if o is order), None)
        logger.info("order %s submitted; rider=%s new_rider=%s",
                    order.id, rider.rider_id if rider else None,
                    new_rider.rider_id if new_rider else None)
        return {"order": order, "new_rider": new_rider, "rider": rider}

    def dispatch_pending(self) -> List[Tuple[Order, Rider]]:
        """Assign every pending order that a rider can take.

        Returns:
            List of (order, rider) pairs assigned during this call.
        """
        pending = globalvar.get_value("pending_orders")
        result: List[Tuple[Order, Rider]] = []
        for order in list(pending):
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            rider.accept_order(order)
            pending.remove(order)
            result.append((order, rider))
        return result

    @staticmethod
    def completed_orders() -> List[Order]:
        """Return all orders that have been delivered."""
        return [o for o in (globalvar.get_value("orders") or [])
                if o.status == "completed"]
