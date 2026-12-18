"""Order creation, distance-first rider assignment and order queries."""

import logging

import config
import globalvar
from order_model import Order
from path_planner import PathPlanner
from rider import IDLE
from system import SystemManager

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the most suitable rider for an order.

    The score is the Manhattan distance from the rider to the restaurant plus
    a load penalty per already-assigned order, so nearby idle riders are
    preferred and busy riders are only chosen when much closer (load balancing).

    Args:
        order: The Order to be assigned.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    penalty = config.get_param("load_penalty")
    best = None
    best_score = None
    for rider in riders:
        score = PathPlanner.manhattan(rider.position, order.res_pos) + penalty * len(rider.orders)
        if best is None or score < best_score or (
                score == best_score and rider.rider_id < best.rider_id):
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates, assigns and queries orders."""

    def __init__(self, system=None):
        """Create the manager.

        Args:
            system: Optional SystemManager used for recruitment decisions.
        """
        self.system = system or SystemManager()

    def create_order(self, values):
        """Create an order from four integers [rx, ry, cx, cy].

        Args:
            values: Sequence of four integers in the range 0-800.

        Returns:
            The new Order, which is also recorded in the order history.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        if len(values) != 4:
            raise ValueError("an order requires exactly four coordinates")
        order = Order(list(values[:2]), list(values[2:]))
        globalvar.get_value("orders", []).append(order)
        logger.info("Created order %d", order.id)
        return order

    def assign_order(self, order):
        """Assign an order to the best rider, recruiting one if none is idle.

        Args:
            order: An Order in the "pending" state.

        Returns:
            Tuple (rider, new_rider_recruited).

        Raises:
            RuntimeError: If no rider can be found or recruited.
        """
        riders = self.system.get_riders()
        new_rider = False
        has_idle = any(r.state == IDLE and not r.orders for r in riders)
        if (not riders or not has_idle) and self.system.can_recruit():
            self.system.recruit_rider()
            new_rider = True
        rider = find_best_rider_for_order(order)
        if rider is None:
            raise RuntimeError("no rider available to accept the order")
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        order.start_tick = self.system.current_tick()
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider, new_rider

    def list_orders(self):
        """Return a copy of all orders created in this session."""
        return list(globalvar.get_value("orders", []) or [])

    def active_orders(self):
        """Return orders that are not yet completed."""
        return [o for o in self.list_orders() if o.status != "completed"]
