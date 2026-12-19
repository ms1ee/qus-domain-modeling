"""Order management: creation, assignment, cancellation and rider selection."""

import logging

import globalvar
from config import SETTINGS
from order_model import Order

logger = logging.getLogger("dispatch.order")


class OrderManager:
    """Handles the order lifecycle: creation, assignment and completion."""

    @staticmethod
    def _orders():
        """Return the global order history list, creating it if missing.

        Returns:
            list[Order]: The order history.
        """
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    def create_order(self, res_pos, cus_pos):
        """Create and record a new order from user coordinates.

        Args:
            res_pos: [restaurant_x, restaurant_y].
            cus_pos: [customer_x, customer_y].

        Returns:
            Order: The created order.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        self._orders().append(order)
        logger.info("Order %d created", order.id)
        return order

    def assign_order(self, order, rider):
        """Assign an order to a rider by appending it to rider.orders.

        Args:
            order: Order to assign.
            rider: Rider receiving the order.

        Returns:
            None

        Raises:
            ValueError: If the order is not in the 'created' state.
        """
        if order.status != "created":
            raise ValueError(f"Order {order.id} cannot be assigned from status '{order.status}'")
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)

    def cancel_order(self, order):
        """Cancel an order that has not been delivered.

        Args:
            order: Order to cancel.

        Returns:
            None
        """
        order.cancel()
        logger.info("Order %d cancelled", order.id)

    def get_orders(self):
        """Return all orders (history included).

        Returns:
            list[Order]: Copy of the order history.
        """
        return list(self._orders())

    def active_orders(self):
        """Return orders that are neither completed nor cancelled.

        Returns:
            list[Order]: In-progress orders.
        """
        return [o for o in self._orders() if o.status not in ("completed", "cancelled")]

    def completed_orders(self):
        """Return completed orders.

        Returns:
            list[Order]: Delivered orders.
        """
        return [o for o in self._orders() if o.status == "completed"]

    def find_order(self, order_id):
        """Find an order by ID.

        Args:
            order_id: Order identifier.

        Returns:
            Order or None
        """
        for order in self._orders():
            if order.id == order_id:
                return order
        return None


def find_best_rider_for_order(order):
    """Select the best rider for an order.

    Strategy: closest rider first, with a load-balancing penalty per active
    order already assigned to the rider. The score is
    ``distance_to_restaurant + load_penalty * active_orders``; ties are broken
    by rider ID.

    Args:
        order: The Order needing a rider.

    Returns:
        Rider or None: The chosen rider, or None if no rider exists.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return None

    def score(rider):
        """Compute the assignment score for a rider (lower is better)."""
        distance = rider.distance_to(order.restaurant_pos)
        load = len(rider.orders)
        return (distance + SETTINGS["load_penalty"] * load, rider.rider_id)

    best = min(riders, key=score)
    logger.debug("Best rider for order %d: %d", order.id, best.rider_id)
    return best
