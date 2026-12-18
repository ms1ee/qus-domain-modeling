"""Order management: creation, dispatching and rider assignment."""

import logging
from typing import TYPE_CHECKING, List, Optional, Sequence

import globalvar
from order_model import Order

if TYPE_CHECKING:
    from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the rider that should serve ``order``.

    The strategy is closest rider first. Each active order a rider already
    carries adds a load penalty, which balances work across riders.

    Args:
        order: The order that needs a rider.

    Returns:
        The best rider, or None if no rider exists.
    """
    riders = globalvar.get_value("riders", []) or []
    penalty = int(globalvar.get_value("load_penalty", 100) or 0)
    best: Optional["Rider"] = None
    best_score: Optional[int] = None
    for rider in riders:
        distance = abs(rider.x - order.restaurant_x) + abs(rider.y - order.restaurant_y)
        score = distance + penalty * len(rider.orders)
        if best_score is None or score < best_score or (
            score == best_score and rider.rider_id < best.rider_id
        ):
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates orders, dispatches them to riders and tracks the queue."""

    def create_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Order:
        """Create a new order and register it in the global order list.

        Args:
            res_pos: Restaurant ``(x, y)`` input coordinates.
            cus_pos: Customer ``(x, y)`` input coordinates.

        Returns:
            The newly created order.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        logger.info("Order %d created", order.id)
        return order

    def dispatch(self, order: Order) -> Optional["Rider"]:
        """Assign ``order`` to the best rider, or queue it if none exists.

        Args:
            order: The order to dispatch.

        Returns:
            The rider the order was assigned to, or None if it was queued.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            order.status = "pending"
            globalvar.get_value("pending_orders").append(order)
            logger.info("Order %d queued: no rider available", order.id)
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def retry_pending(self) -> List[Order]:
        """Try to dispatch queued orders.

        Returns:
            Orders that were successfully assigned during this call.
        """
        assigned: List[Order] = []
        pending = globalvar.get_value("pending_orders")
        for order in list(pending):
            if self.dispatch(order) is not None:
                pending.remove(order)
                assigned.append(order)
        return assigned

    def get_active_orders(self) -> List[Order]:
        """Return all orders that are not yet completed."""
        return [o for o in globalvar.get_value("orders", []) if o.status != "completed"]
