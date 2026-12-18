"""Order management: creation, rider assignment and pending dispatch."""

import logging
from typing import Optional, Tuple

import globalvar
from order_model import Order, find_rider
from path_planner import PathPlanner
from rider import Rider
from system import SystemManager

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for an order using a distance-first score.

    The score is the street distance from the rider to the restaurant plus
    a load penalty per already-assigned order (load balancing). Riders at
    their order capacity are skipped. Ties are broken by rider ID.

    Args:
        order: The order to assign.

    Returns:
        The chosen Rider, or None if no rider can take the order.
    """
    config = globalvar.get_value("config", {}) or {}
    max_orders = int(config.get("max_orders_per_rider", 3))
    penalty = int(config.get("rider_load_penalty", 120))
    planner = PathPlanner()
    best: Optional[Rider] = None
    best_key: Optional[Tuple[int, int]] = None
    for rider in globalvar.get_value("riders", []) or []:
        if len(rider.orders) >= max_orders:
            continue
        distance = planner.route_length(rider.position, order.res_pos)
        score = distance + penalty * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best = rider
    return best


class OrderManager:
    """Creates orders, assigns them to riders and retries pending orders."""

    def __init__(self, system: SystemManager) -> None:
        """Bind the manager to the system that owns funds and riders.

        Args:
            system: The SystemManager used for recruitment.
        """
        self.system = system

    @staticmethod
    def _has_free_rider() -> bool:
        """Return True if at least one rider has no assigned orders."""
        return any(not rider.orders for rider in globalvar.get_value("riders", []) or [])

    def submit(self, restaurant: Tuple[int, int], customer: Tuple[int, int]) -> Tuple[Order, bool]:
        """Create an order and assign it to a rider.

        A new rider is recruited when no free rider exists and funds allow.

        Args:
            restaurant: Raw restaurant coordinates (x, y).
            customer: Raw customer coordinates (x, y).

        Returns:
            (order, new_rider_added)
        """
        order = Order(restaurant, customer)
        globalvar.get_value("orders").append(order)
        added = False
        if not self._has_free_rider() and self.system.can_recruit():
            added = self.system.recruit_rider() is not None
        self._assign(order)
        return order, added

    def _assign(self, order: Order) -> bool:
        """Assign an order to the best available rider if possible."""
        best = find_best_rider_for_order(order)
        if best is None:
            order.status = "unassigned"
            logger.warning("Order #%s is unassigned (no capacity)", order.id)
            return False
        order.assign_to(best.rider_id)
        return True

    def dispatch_pending(self) -> int:
        """Retry assignment for orders that were previously unassigned.

        Returns:
            Number of orders newly assigned.
        """
        assigned = 0
        for order in globalvar.get_value("orders", []) or []:
            if order.status != "unassigned":
                continue
            if not self._has_free_rider() and self.system.can_recruit():
                self.system.recruit_rider()
            if self._assign(order):
                assigned += 1
        return assigned

    @staticmethod
    def find_rider(rider_id: int) -> Optional[Rider]:
        """Return the rider with the given ID, or None."""
        return find_rider(rider_id)
