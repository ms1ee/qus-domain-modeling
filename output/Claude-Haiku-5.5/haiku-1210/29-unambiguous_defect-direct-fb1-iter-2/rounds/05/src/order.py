"""Order management: creation, rider matching and assignment.

``find_best_rider_for_order`` implements a distance-first strategy: the
rider nearest to the restaurant access point is chosen. The number of orders
a rider already carries is used only as a tiebreaker, which balances load
between equally distant riders. A new rider is recruited only when no rider
has spare capacity and funds allow it.
"""

import logging
from typing import List, Optional, Sequence

import globalvar
from order_model import Order
from path_planner import PathPlanner
from rider import Rider
from system import recruit_rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for an order, recruiting one if needed.

    Candidates are riders below the per-rider order cap. The best candidate
    has the smallest tuple ``(distance, number_of_orders)``, where distance is
    the Manhattan distance from the rider to the restaurant access point. If
    no candidate exists, a new rider is recruited when funds allow it.

    Args:
        order: The order to be assigned.

    Returns:
        The chosen Rider, or None if no rider can take the order.
    """
    riders = globalvar.get_value("riders") or []
    max_load = int(globalvar.config_value("max_orders_per_rider"))
    best: Optional[Rider] = None
    best_key = None
    for rider in riders:
        if len(rider.orders) >= max_load:
            continue
        key = (PathPlanner.manhattan(rider.position, order.res_access),
               len(rider.orders))
        if best_key is None or key < best_key:
            best, best_key = rider, key

    if best is None:
        new_rider = recruit_rider()
        if new_rider is not None:
            return new_rider
    return best


class OrderManager:
    """Creates, assigns and tracks delivery orders."""

    @staticmethod
    def parse_order_input(values: Sequence[int]) -> tuple:
        """Split a four-value input into restaurant and customer points.

        Args:
            values: Sequence ``[restaurant_x, restaurant_y, customer_x,
                customer_y]``.

        Returns:
            A tuple ``(restaurant_point, customer_point)``.

        Raises:
            ValueError: If the sequence does not contain four items.
        """
        if len(values) != 4:
            raise ValueError("Order input needs exactly four coordinates")
        return list(values[0:2]), list(values[2:4])

    def create_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Order:
        """Create an order and register it in the global order list.

        Args:
            res_pos: Raw restaurant point in range 0-800.
            cus_pos: Raw customer point in range 0-800.

        Returns:
            The newly created Order.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        order = Order(res_pos, cus_pos)
        orders: List[Order] = globalvar.get_value("orders")
        orders.append(order)
        logger.info("Created order %d restaurant=%s customer=%s",
                    order.id, order.res_pos, order.cus_pos)
        return order

    def assign_order(self, order: Order) -> Optional[Rider]:
        """Assign an order to the best rider and append it to that rider.

        Args:
            order: The order to assign.

        Returns:
            The rider that received the order, or None if none was available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order %d", order.id)
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def list_orders(self) -> List[Order]:
        """Return all orders ever created, in creation order.

        Returns:
            A list of Order objects.
        """
        return list(globalvar.get_value("orders") or [])

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed.

        Returns:
            A list of incomplete Order objects.
        """
        return [o for o in self.list_orders() if o.status != "completed"]

    def completed_orders(self) -> List[Order]:
        """Return delivered orders.

        Returns:
            A list of completed Order objects.
        """
        return [o for o in self.list_orders() if o.status == "completed"]
