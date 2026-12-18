"""Order management: creation, assignment, completion and rider selection."""

import logging
from typing import TYPE_CHECKING, List, Optional, Sequence, Tuple

from globalvar import get_value
from order_model import STATUS_COMPLETED, Order
from path_planner import default_planner, manhattan

if TYPE_CHECKING:  # pragma: no cover
    from rider import Rider
    from system import SystemManager

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the rider that should receive ``order``.

    Strategy: distance first. The rider closest (Manhattan distance) to the
    restaurant wins; ties are broken by the fewest current orders, then by ID.

    Args:
        order: The order to assign.

    Returns:
        The chosen Rider, or None if no riders exist.
    """
    riders = get_value("riders", []) or []
    best = None
    best_key = None
    for rider in riders:
        distance = manhattan(rider.position, order.restaurant_pos)
        key = (distance, rider.load(), rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates orders, assigns them to riders and tracks completion.

    Attributes:
        system: The owning SystemManager (used for recruitment and funds).
        pending_orders: Orders waiting for a rider.
        completed_orders: Delivered orders (delivery history).
        all_orders: Every order ever created, in creation order.
    """

    def __init__(self, system: "SystemManager") -> None:
        self.system = system
        self.pending_orders: List[Order] = []
        self.completed_orders: List[Order] = []
        self.all_orders: List[Order] = []
        self._completed_ids = set()

    def create_order(self, res_pos: Sequence[int],
                     cus_pos: Sequence[int]) -> Order:
        """Create a pending order and register its locations on the grid.

        Args:
            res_pos: Restaurant (x, y).
            cus_pos: Customer (x, y).

        Returns:
            The newly created Order.
        """
        order = Order(res_pos, cus_pos)
        default_planner.grid.mark_location(*order.restaurant_pos)
        default_planner.grid.mark_location(*order.customer_pos)
        self.pending_orders.append(order)
        self.all_orders.append(order)
        logger.info("Order %s created: restaurant %s customer %s",
                    order.id, order.restaurant_pos, order.customer_pos)
        return order

    def dispatch_pending(self) -> List[Tuple[Order, "Rider", bool]]:
        """Assign pending orders to riders, recruiting when needed.

        Recruitment rule: when pending orders outnumber idle riders and the
        system can afford a rider, a new rider is created first.

        Returns:
            A list of ``(order, rider, new_rider_created)`` tuples.
        """
        assignments: List[Tuple[Order, "Rider", bool]] = []
        while self.pending_orders:
            order = self.pending_orders[0]
            created = False
            idle = self.system.idle_rider_count()
            if len(self.pending_orders) > idle and self.system.can_recruit():
                if self.system.recruit_rider() is not None:
                    created = True
            rider = find_best_rider_for_order(order)
            if rider is None:
                logger.warning("No rider available for order %s", order.id)
                break
            self.pending_orders.pop(0)
            rider.orders.append(order)
            order.assign_to(rider.rider_id)
            logger.info("Order %s assigned to rider %s",
                        order.id, rider.rider_id)
            assignments.append((order, rider, created))
        return assignments

    def sync_completed(self) -> List[Order]:
        """Move newly delivered orders from riders into the history list.

        Returns:
            Orders that were completed since the last synchronisation.
        """
        newly_completed: List[Order] = []
        riders = get_value("riders", []) or []
        for rider in riders:
            for order in rider.orders:
                if (order.status == STATUS_COMPLETED
                        and order.id not in self._completed_ids):
                    self._completed_ids.add(order.id)
                    self.completed_orders.append(order)
                    newly_completed.append(order)
                    logger.info("Order %s completed by rider %s at tick %s",
                                order.id, rider.rider_id,
                                order.completion_time)
        return newly_completed

    def active_orders(self) -> List[Order]:
        """Return every order that has not been completed yet."""
        return [o for o in self.all_orders if o.status != STATUS_COMPLETED]
