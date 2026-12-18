"""Order creation, distance-first rider assignment and order queries."""

import logging

import globalvar
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

# Score penalty per already-assigned order, expressed in map units.
# Keeps assignment distance-first while balancing load across riders.
LOAD_PENALTY = 300


def find_best_rider_for_order(order):
    """Select the rider with the lowest assignment score for ``order``.

    Score = Manhattan distance from the rider to the restaurant
            + LOAD_PENALTY * number of orders already assigned.
    Ties are broken by the lower rider ID.

    Args:
        order: The Order to assign.

    Returns:
        Rider or None: The chosen rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    best = None
    best_score = None
    for rider in riders:
        distance = PathPlanner.manhattan((rider.x, rider.y), order.res_pos)
        score = distance + LOAD_PENALTY * len(rider.orders)
        if (best is None or score < best_score
                or (score == best_score and rider.rider_id < best.rider_id)):
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates orders, assigns them to riders and tracks their lifecycle."""

    def __init__(self, system):
        """Bind the manager to a SystemManager used for recruitment.

        Args:
            system: A SystemManager instance.
        """
        self.system = system

    @staticmethod
    def create_order(res_pos, cus_pos):
        """Create an order and register it in the global order list.

        Args:
            res_pos: (x, y) restaurant coordinates (0-800).
            cus_pos: (x, y) customer coordinates (0-800).

        Returns:
            Order: The created order.

        Raises:
            ValueError: If coordinates are invalid.
        """
        order = Order(res_pos, cus_pos,
                      start_time=globalvar.get_value("tick", 0))
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        orders.append(order)
        return order

    def assign_order(self, order):
        """Assign ``order`` to the best rider, recruiting one if needed.

        Args:
            order: An Order in the "created" state.

        Returns:
            tuple[Rider, bool]: The assigned rider and whether a new rider
            was recruited for this order.

        Raises:
            RuntimeError: If no rider is available and none can be recruited.
        """
        new_rider = self.system.ensure_capacity()
        rider = find_best_rider_for_order(order)
        if rider is None:
            order.reject()
            raise RuntimeError("no rider is available and funds are "
                               "insufficient to recruit one")
        order.assign_to(rider.rider_id, globalvar.get_value("tick", 0))
        rider.orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider, new_rider is not None

    @staticmethod
    def all_orders():
        """Return every order created in this session."""
        return list(globalvar.get_value("orders", []) or [])

    def active_orders(self):
        """Return orders that are neither completed nor rejected."""
        return [o for o in self.all_orders()
                if o.status not in ("completed", "rejected")]

    def completed_orders(self):
        """Return orders that have been delivered."""
        return [o for o in self.all_orders() if o.status == "completed"]
