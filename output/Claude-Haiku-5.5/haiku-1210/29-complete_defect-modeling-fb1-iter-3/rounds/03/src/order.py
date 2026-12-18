"""Order management: creation, queueing, and rider assignment."""

import logging
from typing import TYPE_CHECKING, List, Optional, Sequence, Tuple

import config
import globalvar
from order_model import STATUS_COMPLETED, Order
from path_planner import manhattan

if TYPE_CHECKING:  # pragma: no cover
    from rider import Rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional["Rider"]:
    """Select the closest available rider for an order.

    Closest-rider-first strategy: the candidate with the smallest Manhattan
    distance from its current position to the restaurant wins. Ties go to
    the rider with fewer assigned orders (load balancing), then to the
    lower rider ID. Riders at the concurrency limit are skipped.

    Args:
        order: The order needing a rider.

    Returns:
        The chosen ``Rider``, or None if no rider can accept the order.
    """
    riders = globalvar.get_value("riders", []) or []
    limit = config.PARAMS["max_orders_per_rider"]
    best: Optional["Rider"] = None
    best_key: Optional[Tuple[int, int, int]] = None
    for rider in riders:
        if len(rider.orders) >= limit:
            continue
        distance = manhattan((rider.x, rider.y), order.restaurant_pos)
        key = (distance, len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best = rider
    return best


class OrderManager:
    """Creates orders, keeps the pending queue, and assigns riders."""

    def __init__(self) -> None:
        """Initialise empty order collections."""
        self.orders: List[Order] = []
        self.pending: List[Order] = []
        self._active: List[Order] = []

    def create_order(self, coords: Sequence[int], tick: int) -> Order:
        """Create an order from ``[rx, ry, cx, cy]`` and queue it.

        Args:
            coords: Four integer coordinates in 0-800.
            tick: Current simulation tick.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = Order.from_list(coords, start_time=tick)
        self.orders.append(order)
        self.pending.append(order)
        self._active.append(order)
        logger.info("Order %d created at tick %d", order.id, tick)
        return order

    def assign_order(self, order: Order, rider: "Rider") -> None:
        """Assign an order to a rider.

        Appends the order to the rider's ``orders`` list (once) and
        records the assignment on the order.

        Args:
            order: Order to assign.
            rider: Rider receiving the order.
        """
        if order not in rider.orders:
            rider.orders.append(order)
        order.assign_to(rider.rider_id)

    def assign_pending(self) -> List[Tuple[Order, "Rider"]]:
        """Try to assign every pending order, oldest first.

        Returns:
            List of ``(order, rider)`` pairs that were assigned.
        """
        assigned: List[Tuple[Order, "Rider"]] = []
        remaining: List[Order] = []
        for order in self.pending:
            rider = find_best_rider_for_order(order)
            if rider is None:
                remaining.append(order)
                continue
            self.assign_order(order, rider)
            assigned.append((order, rider))
        self.pending = remaining
        return assigned

    def collect_completed(self) -> List[Order]:
        """Remove and return orders that finished since the last call."""
        done = [o for o in self._active if o.status == STATUS_COMPLETED]
        if done:
            self._active = [
                o for o in self._active if o.status != STATUS_COMPLETED
            ]
        return done

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return list(self._active)

    def get_order(self, order_id: int) -> Optional[Order]:
        """Return the order with ``order_id``, or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None
