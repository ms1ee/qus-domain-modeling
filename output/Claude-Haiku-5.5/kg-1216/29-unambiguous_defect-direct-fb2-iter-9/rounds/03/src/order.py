"""Order assignment: best-rider selection and order lifecycle orchestration."""

import logging

import config
import globalvar
from order_model import STATUS_REJECTED, Order
from system import SystemManager

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the rider that should serve ``order``.

    The score is the grid distance from the rider to the restaurant plus a
    load penalty per already-assigned order. Lower scores win; ties are
    broken by rider id. Distance dominates, while the load penalty spreads
    work across riders.

    Args:
        order: The Order to be assigned.

    Returns:
        Rider or None: The best rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    penalty = float(config.get("load_penalty"))
    best = None
    best_key = None
    for rider in riders:
        distance = abs(rider.x - order.res_pos[0]) + abs(rider.y - order.res_pos[1])
        score = distance + penalty * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Order completion itself is performed by the rider when the customer is
    reached; the system credits the delivery fee.
    """

    def __init__(self, system=None):
        """Create the manager.

        Args:
            system: Optional SystemManager; a new wrapper is used otherwise.
        """
        self.system = system or SystemManager()

    def create_order(self, res_pos, cus_pos):
        """Create an order and register it in the order history.

        Args:
            res_pos: (x, y) restaurant position.
            cus_pos: (x, y) customer position.

        Returns:
            Order: The new order.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        logger.info("Created order #%s", order.id)
        return order

    def assign_order(self, order):
        """Assign an order to the best rider, recruiting one if needed.

        A new rider is recruited when no rider is idle and funds allow.

        Args:
            order: The Order to assign.

        Returns:
            tuple: (Rider or None, bool). The bool is True if a new rider was
            recruited. If None is returned the order is marked rejected.
        """
        recruited = None
        if not self.system.has_idle_rider():
            recruited = self.system.recruit_rider()
        rider = find_best_rider_for_order(order)
        if rider is None:
            order.status = STATUS_REJECTED
            logger.warning("Order #%s rejected: no rider available.", order.id)
            return None, False
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order #%s assigned to rider #%s", order.id, rider.rider_id)
        return rider, recruited is not None
