"""Order management: creation, assignment and best-rider selection."""

import logging
from typing import List, Optional

from globalvar import get_config, get_value
from order_model import Order
from rider import Rider

LOGGER = logging.getLogger(__name__)


class OrderManager:
    """Owns all orders created during the simulation.

    Attributes:
        orders: Every order created so far, in creation order.
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.orders: List[Order] = []

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create and register a new order.

        Args:
            res_pos: Restaurant coordinates ``[x, y]``.
            cus_pos: Customer coordinates ``[x, y]``.

        Returns:
            The newly created order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        LOGGER.debug("Created order %d", order.id)
        return order

    def assign(self, order: Order, rider: Rider) -> None:
        """Assign ``order`` to ``rider`` by appending it to ``rider.orders``.

        Args:
            order: Order to assign.
            rider: Rider receiving the order.
        """
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        LOGGER.info("Order %d assigned to rider %d", order.id, rider.rider_id)

    def remove(self, order: Order) -> None:
        """Remove an order that could not be processed from the registry.

        Args:
            order: Order to remove.
        """
        if order in self.orders:
            self.orders.remove(order)

    def active_orders(self) -> List[Order]:
        """Return orders that have not been completed yet."""
        return [o for o in self.orders if o.status != "completed"]

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [o for o in self.orders if o.status == "completed"]


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the rider best suited to take ``order``.

    Strategy: closest rider first. The score is the Manhattan distance from
    the rider to the restaurant plus a load penalty per order already held,
    which balances workload among riders. Ties are broken by rider ID.

    Args:
        order: Order that needs a rider.

    Returns:
        The selected Rider, or None when no rider exists in the system.
    """
    riders = get_value("riders") or []
    if not riders:
        return None
    penalty = int(get_config("load_penalty", 100))
    rx, ry = order.restaurant

    def score(rider: Rider):
        distance = abs(rider.x - rx) + abs(rider.y - ry)
        return (distance + penalty * len(rider.orders), rider.rider_id)

    return min(riders, key=score)
