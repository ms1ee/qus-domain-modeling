"""Order management: creation, assignment and lookup.

Assignment strategy (distance-first):
    Candidate riders are ranked by the Manhattan distance from their current
    position to the restaurant; ties are broken by the number of active
    orders (fewest first) and then by rider ID.
"""

from typing import Any, Dict, List, Optional

import globalvar
from order_model import Order, manhattan
from rider import Rider


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Return the best rider to serve ``order``.

    The closest rider (Manhattan distance to the restaurant) is chosen first.
    Ties are resolved by choosing the rider with the fewest active orders.

    Args:
        order: The order to be assigned.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    best: Optional[Rider] = None
    best_key = None
    for rider in riders:
        key = (
            manhattan(rider.position, order.res_pos),
            len(rider.active_orders()),
            rider.rider_id,
        )
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        orders: All orders created during the session (history included).
    """

    def __init__(self) -> None:
        """Initialise an empty order book."""
        self.orders: List[Order] = []

    def create_order(self, res_x: int, res_y: int, cus_x: int, cus_y: int,
                     tick: int = 0) -> Order:
        """Create and register a new pending order.

        Args:
            res_x, res_y: Restaurant coordinates (0-1000).
            cus_x, cus_y: Customer coordinates (0-1000).
            tick: Creation time.

        Returns:
            The newly created Order.
        """
        order = Order((res_x, res_y), (cus_x, cus_y), start_time=tick)
        self.orders.append(order)
        return order

    def pending_orders(self) -> List[Order]:
        """Return orders that have not yet been assigned to a rider."""
        return [o for o in self.orders if o.status == "pending"]

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [o for o in self.orders if o.status != "completed"]

    def completed_orders(self) -> List[Order]:
        """Return delivered orders."""
        return [o for o in self.orders if o.status == "completed"]

    def assign_order(self, order: Order, tick: int = 0) -> Optional[Rider]:
        """Assign ``order`` to the best rider.

        The order is recorded on the rider by appending it to ``rider.orders``.

        Args:
            order: Pending order to assign.
            tick: Current simulated time.

        Returns:
            The rider the order was assigned to, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        return rider

    def history(self) -> List[Dict[str, Any]]:
        """Return a JSON-serialisable list of all orders."""
        return [o.to_dict() for o in self.orders]
