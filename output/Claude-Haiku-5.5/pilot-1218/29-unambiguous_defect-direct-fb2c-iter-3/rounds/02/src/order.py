"""Order assignment, dispatch and completion handling."""

import logging

import config
import globalvar
from order_model import Order
from path_planner import manhattan

logger = logging.getLogger("dispatch")


def find_best_rider_for_order(order):
    """Select the best available rider for ``order``.

    Selection is distance-first: the available rider closest (Manhattan
    distance) to the restaurant wins. Ties are broken by the lower rider ID
    so the choice is deterministic.

    Args:
        order: The :class:`order_model.Order` needing a rider.

    Returns:
        Rider or None: The chosen available rider, or ``None`` if no rider
        is currently available.
    """
    best = None
    best_key = None
    for rider in globalvar.get_value("riders") or []:
        if not rider.is_available():
            continue
        distance = manhattan((rider.x, rider.y), order.res_pos)
        key = (distance, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


def record_completion(order):
    """Archive a completed order and credit the delivery fee.

    Args:
        order: A completed :class:`order_model.Order`.
    """
    history = globalvar.get_value("order_history")
    if history is None:
        history = []
        globalvar.set_value("order_history", history)
    history.append(order)
    funds = globalvar.get_value("funds") or 0
    globalvar.set_value("funds", funds + config.DELIVERY_FEE)
    logger.info("Order %s completed in %s ticks (distance %s)",
                order.id, order.time_taken, order.distance)


class OrderManager:
    """Creates, assigns and dispatches orders using the system manager.

    Args:
        system: The owning :class:`system.SystemManager`; used to recruit
            riders when none is available.
    """

    def __init__(self, system):
        self.system = system

    def create_order(self, res_pos, cus_pos):
        """Create a new order from restaurant and customer points.

        Args:
            res_pos: Restaurant coordinates ``(x, y)``.
            cus_pos: Customer coordinates ``(x, y)``.

        Returns:
            Order: The newly created order (status ``"pending"``).
        """
        order = Order(res_pos, cus_pos)
        logger.info("Created order %s: %s -> %s",
                    order.id, order.res_pos, order.cus_pos)
        return order

    def assign(self, order, rider):
        """Assign ``order`` to ``rider`` by appending it to the rider list.

        Args:
            order: Order to assign.
            rider: Rider receiving the order.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %s assigned to rider %s",
                    order.id, rider.rider_id)

    def dispatch(self, order):
        """Find or recruit a rider for ``order`` and assign it.

        Args:
            order: Order to dispatch.

        Returns:
            tuple: ``(rider, new_rider)`` where ``rider`` is the assigned
            Rider or None if the order could not be assigned, and
            ``new_rider`` is True if a rider was recruited for it.
        """
        rider = find_best_rider_for_order(order)
        new_rider = False
        if rider is None and self.system.can_recruit():
            rider = self.system.recruit_rider()
            new_rider = True
        if rider is None:
            return None, False
        self.assign(order, rider)
        return rider, new_rider

    def assign_pending(self):
        """Try to dispatch every queued order, keeping those still unplaced."""
        pending = globalvar.get_value("pending_orders")
        if pending is None:
            return
        remaining = []
        for order in pending:
            rider, _ = self.dispatch(order)
            if rider is None:
                remaining.append(order)
        pending[:] = remaining
