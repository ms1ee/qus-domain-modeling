"""Order creation, distance-first assignment and dispatch."""

import logging
import math
from typing import List, Optional, Sequence, Tuple

import globalvar
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Choose the rider that should take ``order``.

    Strategy (distance-first):
        1. Smallest Euclidean distance from the rider to the restaurant,
           ``sqrt((rider_x - restaurant_x)**2 + (rider_y - restaurant_y)**2)``.
        2. Ties are broken by the fewest active orders, then rider ID.

    Args:
        order: The order to be assigned.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return None
    rx, ry = order.res_pos
    best: Optional[Rider] = None
    best_key: Optional[Tuple[float, int, int]] = None
    for rider in riders:
        distance = math.sqrt((rider.x - rx) ** 2 + (rider.y - ry) ** 2)
        load = len(rider.active_orders())
        key = (distance, load, rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates orders, assigns them to riders and tracks pending work."""

    def __init__(self, system_manager) -> None:
        """Bind the manager to the system (used for rider recruitment).

        Args:
            system_manager: Instance of ``system.SystemManager``.
        """
        self.system = system_manager

    @property
    def orders(self) -> List[Order]:
        """All orders created so far (completed ones are kept as history)."""
        return globalvar.get_value("orders", []) or []

    def create_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Order:
        """Create an order stamped with the current tick and queue it.

        Args:
            res_pos: Restaurant ``(x, y)`` as entered by the user.
            cus_pos: Customer ``(x, y)`` as entered by the user.

        Returns:
            The newly created Order (status "created", pending assignment).
        """
        order = Order(res_pos, cus_pos)
        order.start_tick = int(globalvar.get_value("tick", 0) or 0)
        globalvar.get_value("orders").append(order)
        globalvar.get_value("pending_orders").append(order)
        logger.info("Order %s created: %s -> %s", order.id, order.res_pos, order.cus_pos)
        return order

    def assign(self, order: Order, rider: Rider) -> None:
        """Assign ``order`` to ``rider`` by appending it to the rider's list."""
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)

    def dispatch_pending(self) -> List[Tuple[Order, Rider, bool]]:
        """Assign every pending order, recruiting riders when needed.

        Before each assignment the system may recruit a new rider (when
        pending orders outnumber idle riders and funds allow).

        Returns:
            A list of ``(order, rider, new_rider_flag)`` tuples for the orders
            assigned during this call.
        """
        pending = globalvar.get_value("pending_orders")
        results: List[Tuple[Order, Rider, bool]] = []
        while pending:
            order = pending[0]
            recruited = self.system.maybe_recruit(len(pending))
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            self.assign(order, rider)
            pending.pop(0)
            results.append((order, rider, recruited is not None))
        return results

    def submit(
        self, res_pos: Sequence[int], cus_pos: Sequence[int]
    ) -> Tuple[Order, Optional[Rider], bool]:
        """Create an order and dispatch it immediately.

        Returns:
            ``(order, rider, new_rider)``. ``rider`` is None if the order
            remains pending (no rider could be assigned or recruited).
        """
        order = self.create_order(res_pos, cus_pos)
        for dispatched, rider, new_rider in self.dispatch_pending():
            if dispatched is order:
                return order, rider, new_rider
        return order, None, False
