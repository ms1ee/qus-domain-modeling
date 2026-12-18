"""Order management: rider selection, dispatching and pending queue."""

import logging

import globalvar
from order_model import Order

logger = logging.getLogger("dispatch.order")


def _manhattan(a, b):
    """Return the Manhattan distance between two (x, y) points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def find_best_rider_for_order(order):
    """Choose the best rider for an order using a closest-rider-first strategy.

    Candidates are idle riders when any exist; otherwise all riders are
    considered (competitive assignment to busy riders). The chosen rider
    minimises, in order: Manhattan distance from its current position to the
    restaurant, number of already-queued orders (load balancing), and rider ID.

    Args:
        order: Order to be assigned.

    Returns:
        The selected Rider, or None if no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    idle = [r for r in riders if r.state == 0]
    candidates = idle if idle else riders
    best = None
    best_key = None
    for rider in candidates:
        key = (_manhattan(rider.pos, order.res_pos), len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates, assigns and tracks delivery orders."""

    def create_order(self, res_pos, cus_pos):
        """Create an order and register it in the order history.

        Args:
            res_pos: [x, y] restaurant coordinates.
            cus_pos: [x, y] customer coordinates.

        Returns:
            The created Order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        logger.info("Order %d created: restaurant=%s customer=%s",
                    order.id, order.res_pos, order.cus_pos)
        return order

    def assign_order(self, order):
        """Assign an order to the best rider, or queue it as pending.

        Args:
            order: Order to assign.

        Returns:
            The assigned Rider, or None if the order is pending.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            globalvar.get_value("pending_orders").append(order)
            logger.info("Order %d pending: no rider available", order.id)
            return None
        self.dispatch(order, rider)
        return rider

    @staticmethod
    def dispatch(order, rider):
        """Append ``order`` to ``rider.orders`` and record the assignment.

        Args:
            order: Order being assigned.
            rider: Target Rider.
        """
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)

    def assign_pending(self):
        """Try to assign every pending order (FIFO).

        Returns:
            List of (order, rider) tuples that were assigned in this call.
        """
        pending = globalvar.get_value("pending_orders")
        assigned = []
        for order in list(pending):
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            pending.remove(order)
            self.dispatch(order, rider)
            assigned.append((order, rider))
        return assigned

    @staticmethod
    def pending_orders():
        """Return a copy of the pending order list."""
        return list(globalvar.get_value("pending_orders") or [])

    @staticmethod
    def all_orders():
        """Return every order ever created (history)."""
        return list(globalvar.get_value("orders") or [])

    def active_orders(self):
        """Return orders that have not been completed yet."""
        return [o for o in self.all_orders() if o.is_active()]
