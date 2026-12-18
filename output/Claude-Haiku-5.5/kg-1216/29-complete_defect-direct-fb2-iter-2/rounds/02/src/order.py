"""Order management: creation, rider assignment and pending queue."""

import logging
from typing import Any, Dict, List, Optional, Sequence

import globalvar
from order_model import Order
from path_planner import Point, manhattan
from rider import Rider
from system import SystemManager

logger = logging.getLogger(__name__)

LOAD_PENALTY = 100


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for an order using a distance-first strategy.

    The score of each rider is its Manhattan distance to the restaurant plus
    a load penalty per already-assigned order, so the closest rider wins but
    heavily loaded riders are avoided (load balancing). Ties are broken by
    rider ID.

    Args:
        order: The order that needs a rider.

    Returns:
        The selected Rider, or None if no rider exists.
    """
    riders = globalvar.get_value("riders", []) or []
    best: Optional[Rider] = None
    best_key: Optional[tuple] = None
    for rider in riders:
        distance = manhattan(rider.pos, order.res_center)
        key = (distance + LOAD_PENALTY * len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates orders, assigns them to riders and manages the pending queue."""

    def create_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Order:
        """Validate coordinates, create an order and register it.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            The created Order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        logger.info("Order %s created", order.id)
        return order

    def _try_assign(self, order: Order) -> Optional[Rider]:
        """Assign the order to the best rider if one exists.

        Args:
            order: Order to assign.

        Returns:
            The rider the order was assigned to, or None.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        rider.accept_order(order)
        return rider

    def assign(self, order: Order) -> Optional[Rider]:
        """Assign an order, or queue it as pending when no rider is available.

        Args:
            order: Order to assign.

        Returns:
            The assigned Rider, or None if the order is pending.
        """
        pending = globalvar.get_value("pending_orders")
        rider = self._try_assign(order)
        if rider is None:
            if order not in pending:
                pending.append(order)
            order.status = "pending"
            logger.warning("Order %s is pending: no rider available", order.id)
        elif order in pending:
            pending.remove(order)
        return rider

    def process_pending(self) -> List[Order]:
        """Try to assign every pending order.

        Returns:
            Orders that were assigned during this call.
        """
        assigned: List[Order] = []
        pending = globalvar.get_value("pending_orders")
        for order in list(pending):
            if self._try_assign(order) is not None:
                pending.remove(order)
                assigned.append(order)
        return assigned

    def submit(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Dict[str, Any]:
        """Handle a new order request end to end.

        Steps: create the order, credit the order fee, recruit a rider if the
        funds allow it, then assign the order.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            Dictionary with keys ``order``, ``rider`` (Rider or None) and
            ``new_rider`` (Rider or None).

        Raises:
            ValueError: If the coordinates are invalid.
        """
        system = SystemManager()
        order = self.create_order(res_pos, cus_pos)
        system.add_funds(system.config_value("order_fee"))
        new_rider = system.try_recruit()
        rider = self.assign(order)
        return {"order": order, "rider": rider, "new_rider": new_rider}

    def find_order(self, order_id: int) -> Optional[Order]:
        """Look up an order by ID.

        Args:
            order_id: Order identifier.

        Returns:
            The matching Order or None.
        """
        for order in globalvar.get_value("orders", []):
            if order.id == order_id:
                return order
        return None

    def active_orders(self) -> List[Order]:
        """Return all orders that are not yet completed."""
        return [o for o in globalvar.get_value("orders", []) if o.status != "completed"]


__all__ = ["find_best_rider_for_order", "OrderManager", "Point"]
