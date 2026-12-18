"""Order assignment and order management.

Assignment strategy: the closest rider is preferred. A load penalty is added
for every order a rider already holds, so busy riders receive new orders
only when they are clearly closer than idle ones (competitive load balancing).
"""

import logging
from typing import TYPE_CHECKING, List, Optional

from globalvar import get_value, set_value
from order_model import STATUS_COMPLETED, STATUS_PENDING, Order
from path_planner import PathPlanner
from settings import get_param

if TYPE_CHECKING:  # pragma: no cover - import only for type hints
    from rider import Rider

logger = logging.getLogger(__name__)

ORDER_LOAD_PENALTY = 200


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the best rider for ``order``.

    The score of a rider is the Manhattan distance from its position to the
    restaurant plus ``ORDER_LOAD_PENALTY`` per already-assigned order. The
    rider with the lowest score wins; ties go to the lower rider id.

    Args:
        order: Order that needs a rider.

    Returns:
        The selected rider, or None when no rider exists.
    """
    riders = get_value("riders", []) or []
    best = None
    best_score = None
    for rider in riders:
        distance = PathPlanner.manhattan((rider.x, rider.y), order.restaurant)
        score = distance + ORDER_LOAD_PENALTY * len(rider.orders)
        if (best is None or score < best_score
                or (score == best_score and rider.rider_id < best.rider_id)):
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates, assigns and tracks orders."""

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order, register it and book its fee.

        Args:
            res_pos: ``(x, y)`` of the restaurant.
            cus_pos: ``(x, y)`` of the customer.

        Returns:
            The newly created order (status pending until assigned).

        Raises:
            ValueError: If a coordinate is invalid.
            TypeError: If a coordinate is not an integer.
        """
        order = Order(res_pos, cus_pos)
        get_value("orders").append(order)
        get_value("pending_orders").append(order)
        set_value("funds", int(get_value("funds", 0)) + get_param("order_fee"))
        logger.info("Order %d created from %s to %s",
                    order.id, order.raw_restaurant, order.raw_customer)
        return order

    @staticmethod
    def assign(order: Order, rider: "Rider") -> None:
        """Assign ``order`` to ``rider`` by appending it to the rider's list.

        Args:
            order: Order to assign.
            rider: Target rider.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)

    def assign_pending(self) -> List[Order]:
        """Assign as many pending orders as possible, oldest first.

        Returns:
            The list of orders assigned during this call.
        """
        assigned: List[Order] = []
        pending = get_value("pending_orders")
        for order in list(pending):
            if order.status != STATUS_PENDING:
                pending.remove(order)
                continue
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            self.assign(order, rider)
            pending.remove(order)
            assigned.append(order)
        return assigned

    @staticmethod
    def active_orders() -> List[Order]:
        """Return all orders that are not yet completed."""
        return [o for o in get_value("orders", []) if o.status != STATUS_COMPLETED]

    @staticmethod
    def completed_orders() -> List[Order]:
        """Return all completed orders."""
        return [o for o in get_value("orders", []) if o.status == STATUS_COMPLETED]
