"""Order creation, intelligent rider assignment and order management."""

import logging
from typing import List, Optional

import globalvar
from config import settings
from order_model import DispatchError, Order, validate_coordinates
from path_planner import manhattan
from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for an order.

    Strategy: distance-first (closest rider to the restaurant). Each active
    order already on a rider adds a load penalty, so busy riders are only
    chosen when they are much closer, which balances the load.

    Args:
        order: The order to assign.

    Returns:
        The selected Rider, or None when no riders exist.
    """
    riders: List[Rider] = globalvar.get_value("riders", [])
    best: Optional[Rider] = None
    best_key = None
    for rider in riders:
        distance = manhattan(rider.position, order.res_pos)
        score = distance + int(settings["load_penalty"]) * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best = rider
    return best


class OrderManager:
    """Handles order creation, assignment, cancellation and listing."""

    def create_order(self, coords: List[int]) -> Order:
        """Validate coordinates and create an order.

        Args:
            coords: Four integers ``[rx, ry, cx, cy]`` in the range 0-800.

        Returns:
            The newly created Order.

        Raises:
            DispatchError: If the coordinates are invalid.
        """
        rx, ry, cx, cy = validate_coordinates(coords)
        return Order((rx, ry), (cx, cy))

    def assign_order(self, order: Order) -> Optional[Rider]:
        """Assign an order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order, or None if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order #%d", order.id)
            return None
        order.assign_to(rider.rider_id)
        return rider

    def cancel_order(self, order: Order) -> None:
        """Cancel an order that could not be assigned and remove it from the registry.

        Args:
            order: Order to cancel.
        """
        order.status = "cancelled"
        orders = globalvar.get_value("orders", [])
        if order in orders:
            orders.remove(order)
        logger.info("Order #%d cancelled", order.id)

    def all_orders(self) -> List[Order]:
        """Return a copy of all registered orders."""
        return list(globalvar.get_value("orders", []))

    def active_orders(self) -> List[Order]:
        """Return orders that are neither completed nor cancelled."""
        return [o for o in self.all_orders() if o.status not in ("completed", "cancelled")]


__all__ = ["find_best_rider_for_order", "OrderManager", "DispatchError"]
