"""Order assignment: choosing riders and dispatching orders."""

import logging
from typing import List, Optional

from globalvar import get_value
from order_model import Order
from path_planner import PathPlanner, Route, manhattan
from rider import Rider

logger = logging.getLogger("dispatch.order")

# Penalty (in distance units) per order already queued on a rider. It keeps
# the closest-rider strategy while spreading work across riders.
LOAD_PENALTY = 200


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for an order.

    The score of each rider is the Manhattan distance to the restaurant plus
    a load penalty per queued order. The lowest score wins, so the closest
    available rider is chosen first, while busy riders are avoided when
    others are free. Ties are resolved by the lower rider ID.

    Args:
        order: Order that needs a rider.

    Returns:
        The selected Rider, or None when no riders exist.
    """
    riders = get_value("riders") or []
    best: Optional[Rider] = None
    best_score = 0
    for rider in riders:
        distance = manhattan(rider.position(), order.res_pos)
        score = distance + LOAD_PENALTY * len(rider.orders)
        if (
            best is None
            or score < best_score
            or (score == best_score and rider.rider_id < best.rider_id)
        ):
            best, best_score = rider, score
    return best


class OrderManager:
    """Keeps the order history and dispatches orders to riders.

    Attributes:
        orders: Every order registered with the system, in creation order.
        planner: PathPlanner used to estimate route distances.
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.orders: List[Order] = []
        self.planner = PathPlanner()

    def register(self, order: Order) -> None:
        """Add an order to the history.

        Args:
            order: The order to register.
        """
        self.orders.append(order)

    def dispatch(self, order: Order) -> Optional[Rider]:
        """Assign a pending order to the best rider.

        Args:
            order: A pending order.

        Returns:
            The rider that accepted the order, or None if no rider exists.

        Raises:
            ValueError: If the order is not pending.
        """
        if order.status != "pending":
            raise ValueError(f"Order #{order.id} is not pending (status={order.status})")
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        order.distance = self.route_for(rider, order).total_distance
        logger.info("order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def route_for(self, rider: Rider, order: Order) -> Route:
        """Plan the full route: rider -> restaurant -> customer.

        Args:
            rider: The rider that would carry the order.
            order: The order to plan for.

        Returns:
            The planned Route.
        """
        return self.planner.plan_multi(
            rider.position(), [order.res_pos, order.cus_pos], rider.speed
        )

    def active_orders(self) -> List[Order]:
        """Return all orders that have not been completed yet."""
        return [order for order in self.orders if order.status != "completed"]
