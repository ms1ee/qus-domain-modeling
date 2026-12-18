"""Order creation, distance-first rider assignment and dispatch."""

from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Sequence, Tuple

import globalvar
from order_model import STATUS_COMPLETED, Order
from path_planner import PathPlanner

if TYPE_CHECKING:  # pragma: no cover
    from rider import Rider
    from system import SystemManager

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the best rider for ``order``.

    Strategy (distance-first): the rider with the smallest Euclidean distance
    ``sqrt((rx - restaurant_x)^2 + (ry - restaurant_y)^2)`` to the restaurant
    wins. Ties are broken by the fewest active orders, then by rider ID.

    Args:
        order: The order needing a rider.

    Returns:
        The chosen rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", [])
    if not riders:
        return None
    rx, ry = order.restaurant_pos

    def sort_key(rider: "Rider") -> Tuple[float, int, int]:
        distance = math.hypot(rider.x - rx, rider.y - ry)
        return (distance, len(rider.active_orders()), rider.rider_id)

    return min(riders, key=sort_key)


class OrderManager:
    """Creates orders, keeps the pending queue, and dispatches to riders."""

    def __init__(self, system: "SystemManager", planner: Optional[PathPlanner] = None) -> None:
        """Create an order manager.

        Args:
            system: The system manager used for recruitment and rider access.
            planner: Optional path planner; a default one is created if omitted.
        """
        self.system = system
        self._planner = planner or PathPlanner()

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def all_orders(self) -> List[Order]:
        """Return the full order history."""
        return list(globalvar.get_value("orders", []))

    def active_orders(self) -> List[Order]:
        """Return orders that have not been completed."""
        return [o for o in self.all_orders() if o.status != STATUS_COMPLETED]

    def pending_orders(self) -> List[Order]:
        """Return orders waiting for a rider."""
        return globalvar.get_value("pending_orders", [])

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def create_order(self, restaurant_xy: Sequence[Any], customer_xy: Sequence[Any]) -> Order:
        """Create an order and place it in the pending queue.

        Args:
            restaurant_xy: Restaurant (x, y), 0-1000.
            customer_xy: Customer (x, y), 0-1000.

        Returns:
            The created order.

        Raises:
            ValueError: If any coordinate is invalid.
        """
        order = Order(restaurant_xy, customer_xy)
        globalvar.get_value("orders", []).append(order)
        self.pending_orders().append(order)
        logger.info("Created order %d", order.id)
        return order

    def dispatch_pending(self) -> List[Tuple[Order, "Rider"]]:
        """Assign every pending order that can be given to a rider.

        Returns:
            List of (order, rider) pairs assigned during this call.
        """
        assignments: List[Tuple[Order, "Rider"]] = []
        pending = self.pending_orders()
        for order in list(pending):
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            rider.accept_order(order)
            pending.remove(order)
            assignments.append((order, rider))
        return assignments

    def submit_order(self, restaurant_xy: Sequence[Any], customer_xy: Sequence[Any]) -> Dict[str, Any]:
        """Create, recruit for, assign and route a new order.

        Args:
            restaurant_xy: Restaurant (x, y), 0-1000.
            customer_xy: Customer (x, y), 0-1000.

        Returns:
            Dict with keys:
                order: the created Order,
                rider: the assigned Rider or None,
                new_rider: True if a rider was recruited for this order,
                route: corner points from the rider's position through the
                    restaurant to the customer (empty if unassigned),
                eta_ticks: estimated ticks to finish the route,
                route_length: total route length in map units.
        """
        order = self.create_order(restaurant_xy, customer_xy)
        new_riders = self.system.maybe_recruit(len(self.pending_orders()))
        assignments = self.dispatch_pending()

        rider: Optional["Rider"] = None
        for assigned_order, assigned_rider in assignments:
            if assigned_order is order:
                rider = assigned_rider
                break

        route: List[Tuple[int, int]] = []
        eta_ticks = 0
        route_length = 0
        if rider is not None:
            route = self._planner.build_route(
                rider.position(), [order.restaurant_pos, order.customer_pos]
            )
            eta_ticks = self._planner.estimate_ticks(route, rider.speed)
            route_length = self._planner.route_length(route)

        return {
            "order": order,
            "rider": rider,
            "new_rider": bool(new_riders),
            "route": route,
            "eta_ticks": eta_ticks,
            "route_length": route_length,
        }
