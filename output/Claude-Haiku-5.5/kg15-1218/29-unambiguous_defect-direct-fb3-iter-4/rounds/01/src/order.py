"""Order management: creation, rider selection and assignment."""

import logging

import config as cfg
import globalvar
from order_model import Order
from path_planner import manhattan

LOGGER = logging.getLogger("fooddispatch.order")


class NoRiderAvailableError(RuntimeError):
    """Raised when no rider exists to take an order."""


def find_best_rider_for_order(order):
    """Select the best rider for an order using a distance-first rule.

    Cost = Manhattan distance from the rider to the restaurant plus
    ``LOAD_PENALTY`` per order the rider already carries. Ties are broken by
    the lower rider id. The cost function balances load across riders.

    Args:
        order (Order): Order to be assigned.

    Returns:
        Rider | None: The selected rider, or None if no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_key = None
    for rider in riders:
        distance = manhattan(rider.position, order.res_pos)
        key = (distance + cfg.LOAD_PENALTY * len(rider.orders),
               rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates, assigns and tracks delivery orders."""

    def create_order(self, res_pos, cus_pos):
        """Create an order and register it in the global order list.

        Args:
            res_pos (Sequence[int]): Restaurant ``[x, y]`` (0-800).
            cus_pos (Sequence[int]): Customer ``[x, y]`` (0-800).

        Returns:
            Order: The newly created order.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        LOGGER.info("Created order %s", order.id)
        return order

    def assign_order(self, order):
        """Assign an order to the best rider and record it on the rider.

        Args:
            order (Order): Order to assign.

        Returns:
            Rider: The rider that received the order.

        Raises:
            NoRiderAvailableError: If the rider pool is empty.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            raise NoRiderAvailableError("no riders are available")
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        LOGGER.info("Order %s assigned to rider %s",
                    order.id, rider.rider_id)
        return rider

    def all_orders(self):
        """Return every order created in this session.

        Returns:
            list[Order]: Order list.
        """
        return list(globalvar.get_value("orders") or [])

    def active_orders(self):
        """Return orders that are not yet completed or cancelled.

        Returns:
            list[Order]: Active orders.
        """
        return [o for o in self.all_orders()
                if o.status not in ("completed", "cancelled")]
