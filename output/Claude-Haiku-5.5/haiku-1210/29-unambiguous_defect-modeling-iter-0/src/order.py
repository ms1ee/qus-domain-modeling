"""Order creation, rider assignment and order bookkeeping."""

import logging

import globalvar
from order_model import Order
from rider import IDLE

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the best rider for an order using a distance-first score.

    Score = Manhattan distance from the rider to the restaurant plus a load
    penalty per already-assigned order, so nearby riders win and load is
    balanced among equally close riders.

    Args:
        order (Order): The order to be assigned.

    Returns:
        Rider | None: The selected rider, or None if no rider has capacity.
    """
    config = globalvar.get_value("config") or {}
    max_orders = int(config.get("max_orders_per_rider", 3))
    penalty = int(config.get("load_penalty", 150))
    riders = globalvar.get_value("riders") or []
    res_x, res_y = order.res_pos
    best = None
    best_score = None
    for rider in riders:
        load = len(rider.orders)
        if load >= max_orders:
            continue
        distance = abs(rider.x - res_x) + abs(rider.y - res_y)
        score = distance + penalty * load
        if (best is None or score < best_score or
                (score == best_score and rider.rider_id < best.rider_id)):
            best = rider
            best_score = score
    return best


class OrderManager:
    """Create, assign, cancel and query orders.

    Attributes:
        order_list (list[Order]): All orders created during the session.
    """

    def __init__(self):
        """Create an empty order manager."""
        self.order_list = []

    def create_order(self, coords):
        """Create an order from four integer coordinates.

        Args:
            coords (list[int]): ``[restaurant_x, restaurant_y, customer_x,
                customer_y]`` with values in range 0-800.

        Returns:
            Order: The newly created order.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        if len(coords) != 4:
            raise ValueError("An order requires exactly four coordinates")
        order = Order((coords[0], coords[1]), (coords[2], coords[3]))
        self.order_list.append(order)
        logger.info("Created order %d", order.id)
        return order

    def assign_order(self, order, system):
        """Assign an order to the best rider, recruiting one if required.

        A new rider is recruited when no rider is idle and the system can
        afford one, or when no existing rider has spare capacity.

        Args:
            order (Order): The order to assign.
            system (SystemManager): The owning system used for recruitment.

        Returns:
            tuple[Rider | None, bool]: The assigned rider (or None) and whether
            a new rider was recruited for this order.
        """
        riders = globalvar.get_value("riders") or []
        new_rider = None
        has_idle = any(r.state == IDLE and not r.orders for r in riders)
        if not has_idle and system.can_recruit():
            new_rider = system.recruit_rider()
        rider = find_best_rider_for_order(order)
        if rider is None and new_rider is None and system.can_recruit():
            new_rider = system.recruit_rider()
            rider = find_best_rider_for_order(order)
        if rider is None:
            logger.warning("No rider available for order %d", order.id)
            return None, False
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider, new_rider is not None

    def cancel_order(self, order):
        """Remove an order that could not be dispatched.

        Args:
            order (Order): The order to remove.

        Returns:
            bool: True if the order was removed.
        """
        if order in self.order_list and order.rider_id is None:
            self.order_list.remove(order)
            return True
        return False

    def active_orders(self):
        """Return orders that have not been completed.

        Returns:
            list[Order]: Pending or in-progress orders.
        """
        return [o for o in self.order_list if not o.is_completed]

    def completed_orders(self):
        """Return delivered orders.

        Returns:
            list[Order]: Completed orders.
        """
        return [o for o in self.order_list if o.is_completed]
