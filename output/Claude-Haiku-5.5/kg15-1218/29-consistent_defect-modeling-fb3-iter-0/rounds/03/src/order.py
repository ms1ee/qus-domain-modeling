"""Order management: creation, rider assignment, and order bookkeeping."""

import logging
import math
from typing import List, Optional, Sequence, Tuple

import globalvar
from order_model import Order
from rider import Rider

LOGGER = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for an order.

    Strategy: distance-first. Riders are ranked by the Euclidean distance
    ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``; ties are
    broken by the rider with the fewest current orders, then by rider ID.

    Args:
        order: The order to be assigned.

    Returns:
        The selected Rider, or None if no rider exists.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return None
    rx, ry = order.res_pos

    def ranking(rider: Rider) -> Tuple[float, int, int]:
        distance = math.sqrt((rider.x - rx) ** 2 + (rider.y - ry) ** 2)
        return distance, rider.active_order_count(), rider.rider_id

    return min(riders, key=ranking)


class OrderManager:
    """Creates, dispatches, and tracks food delivery orders.

    Attributes:
        system: The SystemManager used for funds and rider recruitment.
        orders: Every order created during this run, in creation order.
    """

    def __init__(self, system_manager) -> None:
        """Create an order manager.

        Args:
            system_manager: SystemManager instance managing funds and riders.
        """
        self.system = system_manager
        self.orders: List[Order] = []

    @property
    def order_count(self) -> int:
        """Return the total number of orders created."""
        return len(self.orders)

    def create_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Order:
        """Create and register a new pending order.

        Args:
            res_pos: Restaurant coordinates (x, y), range 0-800.
            cus_pos: Customer coordinates (x, y), range 0-800.

        Returns:
            The newly created Order.

        Raises:
            ValueError: If coordinates are out of range or malformed.
            TypeError: If coordinates are not integers.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        LOGGER.info("Created order %s", order.id)
        return order

    def dispatch(self, order: Order) -> Tuple[Optional[Rider], bool]:
        """Recruit if needed, then assign the order to the best rider.

        Args:
            order: A pending order.

        Returns:
            A tuple ``(rider, new_rider_added)``. ``rider`` is None if no rider
            could be found; the order then remains pending.
        """
        pending = sum(1 for o in self.orders if o.status == "pending")
        added = self.system.recruit_if_needed(pending)
        rider = find_best_rider_for_order(order)
        if rider is None:
            LOGGER.warning("No rider available for order %s", order.id)
            return None, added
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        LOGGER.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider, added

    def completed_orders(self) -> List[Order]:
        """Return all orders that have been delivered."""
        return [o for o in self.orders if o.status == "completed"]
