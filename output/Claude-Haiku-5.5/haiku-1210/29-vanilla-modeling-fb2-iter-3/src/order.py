"""Order management: creation, distance-first assignment and completion queries."""

import logging
import math
from typing import List, Optional, Tuple

import globalvar
from order_model import Order, validate_coordinate
from path_planner import to_cell_center
from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Return the rider closest to the order's restaurant.

    Distance is Euclidean: sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2).
    Ties are broken by the smaller number of assigned orders (load balancing).

    Args:
        order: The order to assign.

    Returns:
        The best rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", [])
    best: Optional[Rider] = None
    best_key: Optional[Tuple[float, int]] = None
    res_x, res_y = order.res_pos
    for rider in riders:
        distance = math.sqrt((rider.x - res_x) ** 2 + (rider.y - res_y) ** 2)
        key = (distance, len(rider.orders))
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


def assign_order_to_rider(order: Order, rider: Rider) -> None:
    """Assign an order to a rider.

    Args:
        order: Order to assign.
        rider: Rider receiving the order.
    """
    order.assign_to(rider.rider_id)
    rider.orders.append(order)
    logger.info("Order %d assigned to rider R%d", order.id, rider.rider_id)


class OrderManager:
    """Creates orders and dispatches pending orders to riders.

    Order state lives in the global store: ``pending_orders``,
    ``orders`` (all orders) and ``completed_orders``.
    """

    @property
    def pending_orders(self) -> List[Order]:
        """Orders waiting for a rider."""
        return globalvar.get_value("pending_orders", [])

    @property
    def all_orders(self) -> List[Order]:
        """Every order ever created in this session."""
        return globalvar.get_value("orders", [])

    @property
    def completed_orders(self) -> List[Order]:
        """Orders that have been delivered."""
        return globalvar.get_value("completed_orders", [])

    def create_order(self, res_x: int, res_y: int,
                     cus_x: int, cus_y: int) -> Order:
        """Create a pending order from raw input coordinates.

        Input coordinates are converted to the centres of their grid cells.

        Args:
            res_x: Restaurant x (0-800).
            res_y: Restaurant y (0-800).
            cus_x: Customer x (0-800).
            cus_y: Customer y (0-800).

        Returns:
            The newly created order (already in the pending list).

        Raises:
            ValueError: If any coordinate is invalid.
        """
        values = [validate_coordinate(v) for v in (res_x, res_y, cus_x, cus_y)]
        res_pos = to_cell_center(values[0], values[1])
        cus_pos = to_cell_center(values[2], values[3])
        order = Order(res_pos, cus_pos)
        self.all_orders.append(order)
        self.pending_orders.append(order)
        return order

    def dispatch_pending(self) -> List[Tuple[Order, Rider]]:
        """Assign every pending order to its best rider, in arrival order.

        Returns:
            List of ``(order, rider)`` pairs that were assigned in this call.
        """
        assigned: List[Tuple[Order, Rider]] = []
        for order in list(self.pending_orders):
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            assign_order_to_rider(order, rider)
            self.pending_orders.remove(order)
            assigned.append((order, rider))
        return assigned
