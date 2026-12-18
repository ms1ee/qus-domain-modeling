"""Order assignment logic and order management."""

import logging

import config
import globalvar
from order_model import Order
from path_planner import PathPlanner
from rider import Rider  # noqa: F401  (imported for type reference)

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the best rider for an order using a distance-first strategy.

    The score of a candidate is the street distance from the rider to the
    order's restaurant plus a load penalty per already-assigned order.  Riders
    already at capacity are excluded.  Ties are broken by rider ID.

    Args:
        order: The Order to assign.

    Returns:
        The selected Rider, or None if no rider has spare capacity.
    """
    best_rider = None
    best_key = None
    for rider in globalvar.get_value("riders", []):
        load = len(rider.orders)
        if load >= config.MAX_ORDERS_PER_RIDER:
            continue
        distance = PathPlanner.route_length(rider.position, order.restaurant)
        score = distance + config.ORDER_LOAD_PENALTY * load
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best_rider = rider
    return best_rider


class OrderManager:
    """Creates, assigns and cancels orders on behalf of the system."""

    def __init__(self, system):
        """Create the manager.

        Args:
            system: The SystemManager used for rider recruitment.
        """
        self.system = system

    def create_order(self, res_pos, cus_pos):
        """Create and register a new order.

        Args:
            res_pos: Restaurant coordinates ``[x, y]``.
            cus_pos: Customer coordinates ``[x, y]``.

        Returns:
            The new Order.
        """
        order = Order(res_pos, cus_pos)
        logger.info("Order %s created", order.id)
        return order

    def assign_order(self, order):
        """Assign an order to the best available rider, recruiting if needed.

        A new rider is recruited when no idle rider exists and funds and
        rider limits allow it.

        Args:
            order: The Order to assign.

        Returns:
            Tuple ``(rider, new_rider)`` where ``new_rider`` is True if a
            rider was recruited for this order.

        Raises:
            RuntimeError: If no rider can serve the order.
        """
        recruited = None
        riders = globalvar.get_value("riders", [])
        has_idle = any(r.state == config.STATE_IDLE for r in riders)
        if not has_idle:
            recruited = self.system.recruit_rider()

        rider = find_best_rider_for_order(order)
        if rider is None:
            raise RuntimeError("no rider available and recruitment is not possible "
                               "(check funds and rider limit)")
        rider_new = recruited is not None and rider is recruited
        order.assign_to(rider.rider_id)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider, rider_new

    def cancel_order(self, order):
        """Remove an order that could not be assigned from the order list."""
        orders = globalvar.get_value("orders", [])
        if order in orders:
            orders.remove(order)
        logger.info("Order %s cancelled", order.id)

    @staticmethod
    def active_orders():
        """Return all orders that have not been completed yet."""
        return [o for o in globalvar.get_value("orders", []) if o.status != "completed"]
