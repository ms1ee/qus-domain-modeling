"""Order assignment: rider selection, recruitment and order intake."""

import logging

import globalvar
from config import PARAMS
from order_model import Order, STATUS_ASSIGNED, STATUS_PENDING
from path_planner import manhattan
from rider import STATE_IDLE
from system import SystemManager

logger = logging.getLogger("dispatch.assign")


def _rider_score(rider, order):
    """Return the assignment cost of ``rider`` for ``order``.

    The cost is the street distance from the rider to the restaurant plus a
    load penalty per order already held, which balances the workload among
    competing riders.
    """
    distance = manhattan(rider.position, order.res_pos)
    return distance + PARAMS["load_penalty"] * len(rider.orders)


def find_best_rider_for_order(order):
    """Select the best rider for an order using a distance-first strategy.

    If no rider is idle, a new rider is recruited when funds and fleet
    capacity allow, so the new idle rider competes with the existing ones.

    Args:
        order: The Order that needs a rider.

    Returns:
        The selected Rider, or None if no rider can take the order.
    """
    riders = SystemManager.riders()
    candidates = [r for r in riders
                  if len(r.orders) < PARAMS["max_orders_per_rider"]]
    if not any(r.state == STATE_IDLE and not r.orders for r in riders):
        recruited = SystemManager.recruit_rider()
        if recruited is not None:
            candidates.append(recruited)
    if not candidates:
        return None
    return min(candidates,
               key=lambda r: (_rider_score(r, order), r.rider_id))


class OrderManager:
    """Creates, dispatches and tracks orders."""

    @staticmethod
    def create_order(res_pos, cus_pos):
        """Create an order and register it in the global order list.

        Args:
            res_pos: (x, y) restaurant coordinates.
            cus_pos: (x, y) customer coordinates.

        Returns:
            The new Order.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        return order

    @staticmethod
    def dispatch(order):
        """Assign ``order`` to the best rider.

        Args:
            order: A pending Order.

        Returns:
            The rider that received the order, or None if none was available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order %d", order.id)
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    @staticmethod
    def submit(coords):
        """Create and dispatch an order from ``[rx, ry, cx, cy]``.

        Args:
            coords: Sequence of four validated integers.

        Returns:
            Tuple ``(order, rider, new_rider_added)`` where ``rider`` may be
            None and ``new_rider_added`` tells whether recruitment occurred.
        """
        before = len(SystemManager.riders())
        order = OrderManager.create_order(coords[0:2], coords[2:4])
        rider = OrderManager.dispatch(order)
        new_rider_added = len(SystemManager.riders()) > before
        return order, rider, new_rider_added

    @staticmethod
    def retry_pending():
        """Try to dispatch every pending order again.

        Returns:
            Number of orders newly assigned.
        """
        assigned = 0
        for order in OrderManager.active_orders():
            if order.status == STATUS_PENDING:
                if OrderManager.dispatch(order) is not None:
                    assigned += 1
        return assigned

    @staticmethod
    def all_orders():
        """Return every order created in this session."""
        return list(globalvar.get_value("orders", []))

    @staticmethod
    def active_orders():
        """Return orders that have not yet been completed."""
        return [o for o in OrderManager.all_orders()
                if o.status != "completed"]

    @staticmethod
    def completed_orders():
        """Return orders that have been delivered."""
        return [o for o in OrderManager.all_orders()
                if o.status == "completed"]

    @staticmethod
    def get_order(order_id):
        """Return the order with ``order_id`` or None."""
        for order in OrderManager.all_orders():
            if order.id == order_id:
                return order
        return None
