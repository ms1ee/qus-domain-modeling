"""Order management: intake, rider assignment and bookkeeping.

Assignment strategy: the closest rider receives the order, with a penalty per
already-assigned order so that load is balanced among competing riders.
"""

import logging
import math
from typing import TYPE_CHECKING, Any, List, Optional, Sequence

import globalvar
from config import CONFIG
from order_model import Order
from path_planner import PathPlanner

if TYPE_CHECKING:
    from rider import Rider
    from system import SystemManager

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the rider best suited to serve an order.

    Score = Manhattan distance from the rider to the restaurant
    + ``load_weight`` * number of orders already assigned to the rider.
    Ties are broken by lower rider id.

    Args:
        order: The order needing a rider.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    best: Optional["Rider"] = None
    best_key = None
    for rider in riders:
        distance = PathPlanner.manhattan(rider.position, order.res_node)
        score = distance + int(CONFIG["load_weight"]) * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    if best is not None:
        logger.info("Order %d best rider: #%d (score %s)", order.id, best.rider_id, best_key[0])
    return best


class OrderManager:
    """Creates, assigns and tracks delivery orders."""

    def __init__(self, system: "SystemManager") -> None:
        """Create an order manager bound to the system manager.

        Args:
            system: The SystemManager used for recruitment decisions.
        """
        self.system = system

    @staticmethod
    def all_orders() -> List[Order]:
        """Return the list of every order created in this session."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    def completed_orders(self) -> List[Order]:
        """Return all orders with status completed."""
        return [order for order in self.all_orders() if order.status == Order.COMPLETED]

    def create_order(self, res_x: Any, res_y: Any, cus_x: Any, cus_y: Any) -> Order:
        """Create and register a new order.

        Args:
            res_x: Restaurant x coordinate (0-800).
            res_y: Restaurant y coordinate (0-800).
            cus_x: Customer x coordinate (0-800).
            cus_y: Customer y coordinate (0-800).

        Returns:
            The newly created Order.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        order = Order((res_x, res_y), (cus_x, cus_y))
        self.all_orders().append(order)
        logger.info("Created order %d", order.id)
        return order

    def create_from_list(self, values: Sequence[int]) -> Order:
        """Create an order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: If the list does not hold exactly four valid integers.
        """
        if len(values) != 4:
            raise ValueError("an order needs exactly 4 coordinates")
        return self.create_order(*values)

    @staticmethod
    def assign(order: Order, rider: "Rider") -> None:
        """Assign an order to a rider by appending it to ``rider.orders``.

        Args:
            order: Order to assign.
            rider: Rider receiving the order.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)

    def submit(self, values: Sequence[int]) -> dict:
        """Create an order, recruit if needed, assign it and plan the route.

        Steps:
            1. Create the order from coordinates.
            2. Recruit riders while funds are at or above the threshold.
            3. Select the best rider; force a recruit if none exists.
            4. Assign the order and plan the rider -> restaurant -> customer route.

        Args:
            values: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            Dictionary with keys "order", "rider", "new_rider", "route",
            "distance" and "eta".
        """
        order = self.create_from_list(values)
        recruited = self.system.check_recruitment()
        new_rider = recruited > 0
        rider = find_best_rider_for_order(order)
        if rider is None:
            rider = self.system.recruit_rider(forced=True)
            new_rider = True
        self.assign(order, rider)
        route = PathPlanner.plan_route([rider.position, order.res_pos, order.cus_pos])
        distance = PathPlanner.path_length(route)
        eta = math.ceil(distance / rider.speed) if rider.speed > 0 else 0
        return {
            "order": order,
            "rider": rider,
            "new_rider": new_rider,
            "route": route,
            "distance": distance,
            "eta": eta,
        }
