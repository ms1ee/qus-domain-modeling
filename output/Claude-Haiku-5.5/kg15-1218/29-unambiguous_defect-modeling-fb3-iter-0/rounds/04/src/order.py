"""Order lifecycle management and competitive rider assignment."""

import logging
from typing import Dict, List, Optional, Tuple

from globalvar import get_value
from order_model import Order
from rider import Rider
from system import SystemManager

LOGGER = logging.getLogger(__name__)

BACKLOG_DIVISOR = 2


def rider_assignment_cost(rider: Rider, order: Order) -> int:
    """Return the assignment cost of a rider for an order (lower is better).

    The cost is the pickup distance plus half of the rider's existing backlog,
    which balances load between riders.

    Args:
        rider: Candidate rider.
        order: Order to be assigned.

    Returns:
        Integer cost value.
    """
    return rider.distance_to(order.res_pos) + rider.estimated_backlog() // BACKLOG_DIVISOR


def _select_best(riders: List[Rider], order: Order) -> Tuple[Optional[Rider], Optional[int]]:
    """Return the rider with the lowest assignment cost and that cost."""
    best: Optional[Rider] = None
    best_cost: Optional[int] = None
    for rider in riders:
        cost = rider_assignment_cost(rider, order)
        if best_cost is None or cost < best_cost:
            best, best_cost = rider, cost
    return best, best_cost


def find_best_rider_for_order(order: Order) -> Rider:
    """Select the most suitable rider for an order, recruiting one if needed.

    A new rider is recruited when no rider exists, or when the best existing
    rider is too far away and funds allow a recruitment.

    Args:
        order: The order that needs a rider.

    Returns:
        The selected Rider (not yet assigned; the caller appends the order).
    """
    system = SystemManager()
    riders = system.riders
    best, best_cost = _select_best(riders, order)
    if best is None:
        if not system.can_afford_recruit():
            LOGGER.warning("Recruiting with insufficient funds; balance may go negative")
        return system.recruit_rider()
    if (best_cost > system.recruit_distance_threshold
            and len(riders) < system.max_riders
            and system.can_afford_recruit()):
        candidate = system.recruit_rider()
        if rider_assignment_cost(candidate, order) < best_cost:
            return candidate
    return best


class OrderManager:
    """Creates, assigns and tracks orders."""

    def __init__(self) -> None:
        """Bind to the global order history list."""
        if get_value("orders") is None:
            from globalvar import set_value
            set_value("orders", [])
        self.history: List[Order] = get_value("orders")

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create an order and add it to the history.

        Args:
            res_pos: Restaurant coordinates (x, y).
            cus_pos: Customer coordinates (x, y).

        Returns:
            The created Order.
        """
        order = Order(res_pos, cus_pos)
        self.history.append(order)
        return order

    def assign_order(self, order: Order) -> Tuple[Rider, bool]:
        """Assign an order to the best rider.

        Args:
            order: The order to assign.

        Returns:
            Tuple of (assigned rider, whether a new rider was recruited).
        """
        system = SystemManager()
        before = len(system.riders)
        rider = find_best_rider_for_order(order)
        added = len(system.riders) > before
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        rider.accept_pending_orders()
        return rider, added

    def create_and_assign(self, res_pos, cus_pos) -> Tuple[Order, Rider, bool]:
        """Create an order and assign it immediately.

        Returns:
            Tuple of (order, assigned rider, new rider recruited flag).
        """
        order = self.create_order(res_pos, cus_pos)
        rider, added = self.assign_order(order)
        return order, rider, added

    def active_orders(self) -> List[Order]:
        """Return all orders that are not yet completed."""
        return [order for order in self.history if order.status != "completed"]

    def completed_orders(self) -> List[Order]:
        """Return all completed orders."""
        return [order for order in self.history if order.status == "completed"]

    def statistics(self) -> Dict[str, float]:
        """Return summary statistics about completed deliveries."""
        done = self.completed_orders()
        times = [o.time_taken for o in done if o.time_taken is not None]
        effs = [o.efficiency for o in done]
        return {
            "total": len(self.history),
            "completed": len(done),
            "active": len(self.history) - len(done),
            "average_time": round(sum(times) / len(times), 2) if times else 0.0,
            "average_efficiency": round(sum(effs) / len(effs), 2) if effs else 0.0,
        }
