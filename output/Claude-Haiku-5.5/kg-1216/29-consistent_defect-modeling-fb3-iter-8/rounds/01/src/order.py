"""Order assignment and order bookkeeping.

Assignment strategy:
    * The nearest rider (Manhattan distance to the restaurant) is preferred.
    * Ties are broken by the rider with the fewest current active orders.
"""

import logging
from typing import TYPE_CHECKING, List, Optional

import globalvar
from order_model import Order, manhattan_distance
from path_planner import PathPlanner, Route

if TYPE_CHECKING:
    from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the most suitable rider for ``order``.

    The rider closest to the restaurant (Manhattan distance) is chosen. If
    several riders are equally close, the one with the fewest active orders
    wins, and finally the lowest rider ID.

    Args:
        order: Order that needs a rider.

    Returns:
        The selected :class:`Rider`, or ``None`` when no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None

    def sort_key(rider: "Rider"):
        return (
            manhattan_distance(rider.position, order.restaurant),
            len(rider.active_orders()),
            rider.rider_id,
        )

    return min(riders, key=sort_key)


class OrderManager:
    """Creates, queues, assigns and tracks orders.

    Attributes:
        orders: Every order created during this run (history included).
        pending: Orders waiting for a rider.
        planner: Path planner used to compute route previews.
    """

    def __init__(self, planner: Optional[PathPlanner] = None) -> None:
        """Create an empty order manager."""
        self.orders: List[Order] = []
        self.pending: List[Order] = []
        self.planner = planner if planner is not None else PathPlanner()

    def add_pending(self, order: Order) -> None:
        """Register a new order and place it in the pending queue."""
        self.orders.append(order)
        self.pending.append(order)
        logger.info("Order #%d queued", order.id)

    def assign(self, order: Order) -> Optional["Rider"]:
        """Assign ``order`` to the best rider.

        Args:
            order: A pending order.

        Returns:
            The rider that received the order, or ``None`` if no rider exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order #%d", order.id)
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        if order in self.pending:
            self.pending.remove(order)
        return rider

    def build_route(self, rider: "Rider", order: Order) -> Route:
        """Plan the rider's route: current position -> restaurant -> customer."""
        return self.planner.plan_route(
            rider.position, [order.restaurant, order.customer], rider.speed
        )

    def completed_orders(self) -> List[Order]:
        """Return all delivered orders."""
        return [order for order in self.orders if not order.is_active()]

    def active_orders(self) -> List[Order]:
        """Return all orders that are pending or in progress."""
        return [order for order in self.orders if order.is_active()]
