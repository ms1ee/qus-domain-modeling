"""Order assignment: rider selection and order management."""

import logging

import config
import globalvar
from grid import manhattan
from order_model import Order

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the most suitable rider for an order.

    Distance-first strategy: the score of a rider is the street distance from
    the rider to the restaurant access point plus a load penalty per already
    assigned order. Riders at their order capacity are skipped. Ties are
    resolved in favour of the lower rider ID.

    Args:
        order: The Order to be assigned.

    Returns:
        Rider | None: The chosen rider, or None if no rider has spare capacity.
    """
    riders = globalvar.get_value("riders") or []
    max_load = config.setting("max_orders_per_rider")
    penalty = config.setting("load_penalty")
    best = None
    best_score = None
    for rider in riders:
        if len(rider.orders) >= max_load:
            continue
        distance = manhattan(rider.position, order.restaurant_access)
        score = distance + penalty * len(rider.orders)
        if (best is None or score < best_score
                or (score == best_score and rider.rider_id < best.rider_id)):
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates, dispatches and tracks orders.

    The order history is stored in the global variable ``"orders"``.
    """

    @property
    def orders(self):
        """List of every order created in this session."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    def create_order(self, res_pos, cus_pos):
        """Create and record a new order.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            Order: The newly created order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        logger.info("Created order %s", order.id)
        return order

    def dispatch(self, order):
        """Assign an order to the best available rider.

        Args:
            order: Order to assign.

        Returns:
            Rider | None: The rider that received the order, or None.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order %s", order.id)
            return None
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def active_orders(self):
        """Return orders that are neither completed nor rejected."""
        return [o for o in self.orders if o.status not in ("completed", "rejected")]

    def completed_orders(self):
        """Return orders that have been delivered."""
        return [o for o in self.orders if o.status == "completed"]
