"""Order management and distance-first rider assignment."""

import logging
from typing import List, Optional

from globalvar import DEFAULT_CONFIG, get_value
from order_model import Order, STATUS_ASSIGNED
from path_planner import PathPlanner, Point
from rider import Rider

logger = logging.getLogger(__name__)


class OrderManager:
    """Creates, assigns, tracks and reports on orders.

    Orders are stored in the global ``"orders"`` list. Route estimates are
    produced by the shared PathPlanner.
    """

    def __init__(self) -> None:
        """Create the order manager with its own path planner."""
        self.planner = PathPlanner()

    @property
    def orders(self) -> List[Order]:
        """All orders ever created in this session."""
        return get_value("orders", [])

    def create_order(self, res_pos, cus_pos) -> Order:
        """Validate coordinates, build an Order and register it.

        Args:
            res_pos: Restaurant (x, y).
            cus_pos: Customer (x, y).

        Returns:
            The newly created Order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("Created order %s", order.id)
        return order

    def cancel(self, order: Order) -> None:
        """Remove an order that could not be assigned."""
        if order in self.orders:
            self.orders.remove(order)

    def assign(self, order: Order, rider: Rider) -> None:
        """Attach an order to a rider.

        Args:
            order: The order to assign.
            rider: The rider receiving the order.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Assigned order %s to rider %s", order.id, rider.rider_id)

    def estimate_route(self, rider: Rider, order: Order) -> List[Point]:
        """Plan the full route rider -> restaurant -> customer for display.

        Args:
            rider: Rider whose current position is the starting point.
            order: Order to estimate.

        Returns:
            Unit-step route points including both legs.
        """
        to_pickup = self.planner.plan_path(rider.position, order.pickup_node)
        to_delivery = self.planner.plan_path(order.pickup_node, order.delivery_node)
        return to_pickup + to_delivery

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [order for order in self.orders if order.is_active]

    def completed_orders(self) -> List[Order]:
        """Return orders that have been delivered."""
        return [order for order in self.orders if not order.is_active]


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the most suitable rider for an order.

    Score = Manhattan distance from the rider to the restaurant pickup node
    plus a load penalty per already-assigned order. Lowest score wins; ties
    are broken by rider ID. This is distance-first with load balancing.

    Args:
        order: The order needing a rider.

    Returns:
        The chosen Rider, or None if no riders exist.
    """
    config = get_value("config", DEFAULT_CONFIG)
    penalty = int(config.get("load_penalty", DEFAULT_CONFIG["load_penalty"]))
    pickup_x, pickup_y = order.pickup_node
    best: Optional[Rider] = None
    best_key = None
    for rider in get_value("riders", []) or []:
        distance = abs(rider.x - pickup_x) + abs(rider.y - pickup_y)
        score = distance + penalty * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best = rider
    return best
