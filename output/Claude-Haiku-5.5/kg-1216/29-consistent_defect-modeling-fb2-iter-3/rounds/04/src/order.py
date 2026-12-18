"""Order creation, assignment and dispatch.

The assignment strategy is distance-first: the rider closest to the
restaurant (Euclidean distance, as in the PRD formula) receives the order.
Ties are broken by the number of active orders (fewest first), then by ID.
"""

import logging
import math

import globalvar
from order_model import Order

LOGGER = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Find the best rider for an order.

    Args:
        order: Order whose restaurant location is used as the reference.

    Returns:
        The selected Rider, or None if there are no riders at all.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return None
    rx, ry = order.restaurant_x, order.restaurant_y

    def sort_key(candidate):
        distance = math.sqrt((candidate.x - rx) ** 2 + (candidate.y - ry) ** 2)
        return (distance, len(candidate.active_orders()), candidate.rider_id)

    return min(riders, key=sort_key)


class OrderManager:
    """Creates orders, recruits riders for pending orders and assigns orders."""

    def __init__(self, system):
        """Create an order manager.

        Args:
            system: SystemManager used for recruitment and funds.
        """
        self.system = system
        self.pending_orders = []

    def create_order(self, res_pos, cus_pos):
        """Create an order and record it in the global order history.

        Args:
            res_pos: (x, y) restaurant location.
            cus_pos: (x, y) customer location.

        Returns:
            The new Order.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders", []).append(order)
        LOGGER.info("Order #%s created", order.id)
        return order

    def recruit_for_pending(self):
        """Recruit riders while pending orders exceed idle riders.

        Returns:
            List of newly recruited Rider objects.
        """
        recruited = []
        while True:
            new_rider = self.system.try_recruit(len(self.pending_orders))
            if new_rider is None:
                break
            recruited.append(new_rider)
        return recruited

    def dispatch_pending(self):
        """Assign every pending order that can currently be assigned.

        Returns:
            List of (Order, Rider) tuples for orders assigned in this call.
        """
        pairs = []
        for order in list(self.pending_orders):
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            rider.orders.append(order)
            order.assign_to(rider.rider_id)
            self.pending_orders.remove(order)
            pairs.append((order, rider))
            LOGGER.info("Order #%s assigned to rider #%s", order.id, rider.rider_id)
        return pairs

    def submit(self, res_pos, cus_pos):
        """Create an order, recruit if needed and assign it.

        Args:
            res_pos: (x, y) restaurant location.
            cus_pos: (x, y) customer location.

        Returns:
            Dict with keys:
                "order": the Order
                "new_rider_added": bool
                "new_riders": list of recruited Riders
                "rider": the Rider the order was assigned to, or None
        """
        order = self.create_order(res_pos, cus_pos)
        self.pending_orders.append(order)
        new_riders = self.recruit_for_pending()
        pairs = self.dispatch_pending()
        assigned_rider = None
        for pending_order, rider in pairs:
            if pending_order is order:
                assigned_rider = rider
                break
        return {
            "order": order,
            "new_rider_added": bool(new_riders),
            "new_riders": new_riders,
            "rider": assigned_rider,
        }
