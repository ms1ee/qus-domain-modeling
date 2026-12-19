"""Order management: creation, validation, completion records and rider matching."""

import logging

import globalvar
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

COORD_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")


def find_best_rider_for_order(order):
    """Select the most suitable rider for ``order``.

    The score combines the estimated time for the rider to reach the
    restaurant (route length divided by speed) with a load penalty per
    already-assigned order. This favours nearby, lightly loaded riders and
    balances the load among competing riders. Ties are broken by fewer
    orders and then by lower rider ID.

    Args:
        order: The Order to be assigned.

    Returns:
        The chosen Rider, or None if no rider currently exists.
    """
    riders = globalvar.get_value("riders", [])
    if not riders:
        return None
    planner = PathPlanner()
    penalty = globalvar.get_value("params", {}).get("load_penalty", 0)
    best = None
    best_key = None
    for rider in riders:
        route = planner.plan_route(rider.position, [order.res_pos])
        distance = planner.path_length(route)
        cost = distance / rider.speed + len(rider.orders) * penalty
        key = (cost, len(rider.orders), rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best = rider
    logger.debug("Order %d matched to rider %s", order.id,
                 best.rider_id if best else None)
    return best


class OrderManager:
    """Creates, validates and tracks orders."""

    @staticmethod
    def validate_coordinates(values):
        """Validate the four order coordinates.

        Args:
            values: Sequence ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            Tuple of the four validated integers.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        values = list(values)
        if len(values) != 4:
            raise ValueError("exactly four coordinates are required: "
                             "restaurant_x restaurant_y customer_x customer_y.")
        size = globalvar.get_value("params", {}).get("map_size", 800)
        for label, value in zip(COORD_LABELS, values):
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{label} must be an integer.")
            if not 0 <= value <= 800:
                raise ValueError(f"{label}={value} is out of range 0-800.")
        return tuple(values)

    def create_order(self, values):
        """Create an order from four integer coordinates and register it.

        Args:
            values: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The newly created Order.
        """
        coords = self.validate_coordinates(values)
        order = Order((coords[0], coords[1]), (coords[2], coords[3]))
        globalvar.get_value("orders").append(order)
        logger.info("Created order %d: restaurant %s customer %s",
                    order.id, order.res_pos, order.cus_pos)
        return order

    @staticmethod
    def discard(order):
        """Remove an order from the registry (used when dispatch fails)."""
        orders = globalvar.get_value("orders", [])
        if order in orders:
            orders.remove(order)

    @staticmethod
    def all_orders():
        """Return a copy of all orders, in creation order."""
        return list(globalvar.get_value("orders", []))

    def active_orders(self):
        """Return orders that have not been completed."""
        return [o for o in self.all_orders() if o.status != "completed"]

    def completed_orders(self):
        """Return orders that have been delivered."""
        return [o for o in self.all_orders() if o.status == "completed"]
