"""Order assignment: rider selection and order lifecycle orchestration."""

import logging

from globalvar import MAX_LOAD, get_value
from order_model import Order, manhattan

logger = logging.getLogger(__name__)

# Score penalty per order already held by a rider (distance-first strategy
# with load balancing between competing riders).
LOAD_PENALTY = 150


def find_best_rider_for_order(order):
    """Select the best rider for an order using a distance-first score.

    Score = distance(rider, restaurant) + LOAD_PENALTY * number_of_orders.
    Only riders below ``MAX_LOAD`` are considered.

    Args:
        order (Order): Order to assign.

    Returns:
        Rider: The rider with the lowest score.

    Raises:
        LookupError: If there are no riders or all riders are at capacity.
    """
    riders = get_value("riders", []) or []
    if not riders:
        raise LookupError("no riders available")
    candidates = [r for r in riders if len(r.orders) < MAX_LOAD]
    if not candidates:
        raise LookupError("all riders are at full capacity")

    def score(rider):
        distance = manhattan((rider.x, rider.y), order.res_pos)
        return distance + LOAD_PENALTY * len(rider.orders)

    return min(candidates, key=score)


class OrderManager:
    """Creates, assigns and retries orders.

    Attributes:
        system (SystemManager): System manager used for rider recruitment.
    """

    def __init__(self, system):
        """Create the order manager.

        Args:
            system (SystemManager): The system manager.
        """
        self.system = system

    @property
    def pending(self):
        """list[Order]: Orders waiting for a rider."""
        return get_value("pending_orders", [])

    def create_order(self, coords):
        """Create an order from four integer coordinates and register it.

        Args:
            coords (sequence[int]): [restaurant_x, restaurant_y,
                customer_x, customer_y] in the range 0-800.

        Returns:
            Order: The newly created order.

        Raises:
            ValueError: If the coordinate count is wrong or values are invalid.
        """
        if len(coords) != 4:
            raise ValueError("an order needs exactly four coordinates")
        order = Order((coords[0], coords[1]), (coords[2], coords[3]))
        get_value("orders", []).append(order)
        return order

    def assign_order(self, order):
        """Assign an order to the best rider, recruiting one if needed.

        If no rider can take the order and recruitment is impossible, the
        order is queued as pending.

        Args:
            order (Order): Order to assign.

        Returns:
            tuple[Rider | None, bool]: (assigned rider or None,
            True if a new rider was recruited for this order).
        """
        rider, new_rider = self._try_assign(order)
        if rider is None:
            self.pending.append(order)
            logger.warning("Order %s queued as pending", order.id)
        return rider, new_rider

    def retry_pending(self):
        """Try to assign every pending order again.

        Returns:
            list[Order]: Orders that were assigned during this call.
        """
        assigned = []
        for order in list(self.pending):
            rider, _ = self._try_assign(order)
            if rider is not None:
                self.pending.remove(order)
                assigned.append(order)
        return assigned

    def _try_assign(self, order):
        """Attempt assignment without touching the pending queue.

        Args:
            order (Order): Order to assign.

        Returns:
            tuple[Rider | None, bool]: (rider or None, recruited flag).
        """
        new_rider = False
        try:
            rider = find_best_rider_for_order(order)
        except LookupError:
            rider = self.system.recruit_rider()
            if rider is None:
                return None, False
            new_rider = True
        order.assign_to(rider.rider_id)
        return rider, new_rider
