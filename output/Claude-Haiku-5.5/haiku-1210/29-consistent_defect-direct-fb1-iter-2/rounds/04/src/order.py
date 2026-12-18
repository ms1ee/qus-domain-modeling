"""Order management: creation, rider assignment, and completion tracking."""

import logging

import globalvar
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the best rider for an order.

    Selection rule (per PRD: always assign to the rider with the fewest
    current orders): the primary key is the number of active orders. Ties are
    broken by the Euclidean distance between the rider's position and the
    restaurant, ``sqrt((rx - x)^2 + (ry - y)^2)``, and then by rider ID.

    Args:
        order: The ``Order`` to be assigned.

    Returns:
        The selected ``Rider``, or None if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None

    def key(rider):
        return (
            len(rider.active_orders()),
            PathPlanner.euclidean(rider.position(), order.res_pos),
            rider.rider_id,
        )

    return min(riders, key=key)


class OrderManager:
    """Creates orders, manages the pending queue, and assigns riders."""

    def create_order(self, res_pos, cus_pos):
        """Create an order and place it in the pending queue.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            The newly created ``Order``.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        globalvar.get_value("pending_orders").append(order)
        logger.info("Created order %s", order.id)
        return order

    def pending_orders(self):
        """Return the list of orders waiting for a rider."""
        return list(globalvar.get_value("pending_orders") or [])

    def assign_pending(self):
        """Assign queued orders to the best available rider, in FIFO order.

        Returns:
            List of ``(order, rider)`` tuples for orders assigned in this call.
        """
        pending = globalvar.get_value("pending_orders")
        assigned = []
        while pending:
            order = pending[0]
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            order.assign_to(rider.rider_id)
            pending.pop(0)
            assigned.append((order, rider))
        return assigned

    def completed_orders(self):
        """Return all orders with status "completed"."""
        return [o for o in globalvar.get_value("orders") or []
                if o.status == "completed"]
