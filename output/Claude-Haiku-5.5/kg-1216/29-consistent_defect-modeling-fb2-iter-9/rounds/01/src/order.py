"""Order creation, assignment and rider selection."""

import logging

import globalvar
from grid import GridMap, euclidean
from order_model import Order

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order):
    """Choose the best rider for an order.

    Distance-first strategy: the rider with the smallest Euclidean distance
    ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)`` to the
    restaurant is chosen. Ties are broken by the rider with the fewest
    pending orders, then by the lowest rider ID.

    Args:
        order: The ``Order`` to be assigned.

    Returns:
        The selected ``Rider``, or ``None`` if there are no riders.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    return min(
        riders,
        key=lambda rider: (
            euclidean((rider.x, rider.y), order.res_pos),
            len(rider.pending_orders()),
            rider.rider_id,
        ),
    )


class OrderManager:
    """Creates, assigns and tracks orders."""

    def __init__(self):
        """Create an order manager (orders are stored in globalvar)."""
        self._grid = GridMap()

    def create_order(self, res_x, res_y, cus_x, cus_y):
        """Create an order from raw input coordinates.

        Input coordinates are converted to the top-left corner of the grid
        cell that contains them.

        Args:
            res_x: Restaurant x coordinate.
            res_y: Restaurant y coordinate.
            cus_x: Customer x coordinate.
            cus_y: Customer y coordinate.

        Returns:
            The newly created ``Order``.
        """
        res_pos = self._grid.cell_origin(res_x, res_y)
        cus_pos = self._grid.cell_origin(cus_x, cus_y)
        order = Order(res_pos, cus_pos)
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        orders.append(order)
        logger.info("created order %s", order.id)
        return order

    def assign(self, order):
        """Assign an order to the best rider.

        Args:
            order: The ``Order`` to assign.

        Returns:
            The rider the order was assigned to, or ``None`` if no rider
            exists.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("no rider available for order %s", order.id)
            return None
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        return rider

    def all_orders(self):
        """Return a list of every order created so far."""
        return list(globalvar.get_value("orders") or [])

    def unassigned_orders(self):
        """Return orders that have not been assigned to any rider."""
        return [o for o in self.all_orders() if o.status == "created"]

    def completed_orders(self):
        """Return orders that have been delivered."""
        return [o for o in self.all_orders() if o.status == "completed"]
