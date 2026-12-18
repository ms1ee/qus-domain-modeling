"""Order management: creation, distance-first rider assignment, and history."""

from typing import TYPE_CHECKING, List, Optional

import globalvar
from order_model import Order

if TYPE_CHECKING:  # pragma: no cover - imported for type hints only
    from rider import Rider


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the best rider for an order.

    Strategy: closest rider first. Each candidate's score is the Manhattan
    distance from the rider to the restaurant plus a load penalty per queued
    order, so distance dominates and load balancing breaks near ties. Riders
    already at the queue limit are skipped. Ties are resolved by lower ID.

    Args:
        order: The order needing a rider.

    Returns:
        The selected Rider, or None when no rider can accept the order.
    """
    riders = globalvar.get_value("riders", []) or []
    max_orders = int(globalvar.get_setting("max_orders_per_rider"))
    penalty = int(globalvar.get_setting("load_penalty"))

    best: Optional["Rider"] = None
    best_key = None
    rx, ry = order.res_pos
    for rider in riders:
        if len(rider.orders) >= max_orders:
            continue
        distance = abs(rider.x - rx) + abs(rider.y - ry)
        score = distance + penalty * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best = rider
    return best


class OrderManager:
    """Creates, assigns, and tracks orders.

    The order history is stored in the global variable "orders".
    """

    def __init__(self) -> None:
        """Ensure the global order history exists."""
        if globalvar.get_value("orders") is None:
            globalvar.set_value("orders", [])

    @property
    def _store(self) -> List[Order]:
        """The shared order history list."""
        return globalvar.get_value("orders")

    @property
    def orders(self) -> List[Order]:
        """A copy of the full order history."""
        return list(self._store)

    @property
    def active_orders(self) -> List[Order]:
        """Orders that have not been completed yet."""
        return [o for o in self._store if o.status != "completed"]

    @property
    def completed_orders(self) -> List[Order]:
        """Orders that have been delivered."""
        return [o for o in self._store if o.status == "completed"]

    def find_order(self, order_id: int) -> Optional[Order]:
        """Look up an order by ID.

        Args:
            order_id: Order identifier.

        Returns:
            The matching order or None.
        """
        for order in self._store:
            if order.id == order_id:
                return order
        return None

    def create_order(self, res_x: int, res_y: int, cus_x: int, cus_y: int) -> Order:
        """Create and record a new order.

        Args:
            res_x: Restaurant x coordinate (0-800).
            res_y: Restaurant y coordinate (0-800).
            cus_x: Customer x coordinate (0-800).
            cus_y: Customer y coordinate (0-800).

        Returns:
            The newly created Order.

        Raises:
            ValueError: If a coordinate is out of range.
            TypeError: If a coordinate is not an integer.
        """
        order = Order([res_x, res_y], [cus_x, cus_y])
        self._store.append(order)
        return order

    def assign_order(self, order: Order) -> Optional["Rider"]:
        """Assign an order to the best available rider.

        Appends the order to the rider's order list and records the rider ID
        on the order.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or None if none was available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        return rider
