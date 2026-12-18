"""Order assignment: best-rider selection and order registry."""

import logging
from typing import Any, List, Optional, Sequence, TYPE_CHECKING

import config
import globalvar
from order_model import Order
from path_planner import manhattan

if TYPE_CHECKING:
    from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the best rider for an order.

    The score is the Manhattan distance from the rider to the restaurant plus
    a load penalty per already-assigned order. Lower scores win, which favors
    nearby riders while balancing load. Ties go to the lower rider ID.

    Args:
        order: The order to assign.

    Returns:
        The chosen Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    penalty = config.get("load_penalty")
    best: Optional["Rider"] = None
    best_key: Any = None
    for rider in riders:
        distance = manhattan((rider.x, rider.y), order.res_pos)
        score = distance + penalty * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


def assign_order(order: Order) -> Optional["Rider"]:
    """Assign an order to the best rider by appending it to rider.orders.

    Args:
        order: The order to assign.

    Returns:
        The rider that received the order, or None if no rider is available.
    """
    rider = find_best_rider_for_order(order)
    if rider is None:
        logger.warning("No rider available for order %s", order.id)
        return None
    rider.orders.append(order)
    order.assign_to(rider.rider_id)
    logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
    return rider


class OrderManager:
    """Creates orders and keeps the global order history."""

    def __init__(self) -> None:
        """Ensure the order history list exists in global storage."""
        if globalvar.get_value("orders") is None:
            globalvar.set_value("orders", [])

    @property
    def history(self) -> List[Order]:
        """Return the list of all orders created so far."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    def create_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Order:
        """Create an order and record it in the history.

        Args:
            res_pos: Restaurant coordinates [x, y].
            cus_pos: Customer coordinates [x, y].

        Returns:
            The created Order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        self.history.append(order)
        return order

    def active_orders(self) -> List[Order]:
        """Return orders that have not been completed."""
        return [order for order in self.history if order.status != "completed"]

    def find(self, order_id: int) -> Optional[Order]:
        """Look up an order by ID.

        Args:
            order_id: Order identifier.

        Returns:
            The matching Order or None.
        """
        for order in self.history:
            if order.id == order_id:
                return order
        return None
