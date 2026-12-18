"""Order creation, rider assignment and completion handling."""

import logging

import globalvar
from grid import manhattan
from order_model import Order
from path_planner import PathPlanner
from system import get_manager

logger = logging.getLogger(__name__)

_planner = PathPlanner()


def find_best_rider_for_order(order):
    """Select the best rider for an order using distance-first assignment.

    Score = Manhattan distance from the rider to the restaurant plus a load
    penalty per already-assigned order. Riders at full capacity are skipped.
    If no rider is available, a new rider is recruited when funds allow.

    Args:
        order (Order): Order to assign.

    Returns:
        Rider: The selected (possibly newly recruited) rider.

    Raises:
        RuntimeError: If no rider is available and none can be recruited.
    """
    config = globalvar.get_value("config") or {}
    max_load = config.get("max_orders_per_rider", 3)
    penalty = config.get("load_penalty", 150)
    best = None
    best_key = None
    for rider in globalvar.get_value("riders") or []:
        load = len(rider.orders)
        if load >= max_load:
            continue
        distance = manhattan((rider.x, rider.y), order.res_pos)
        key = (distance + penalty * load, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    if best is None:
        best = get_manager().recruit_rider()
        if best is None:
            raise RuntimeError("No rider available and insufficient funds to recruit one")
        logger.info("no free rider; recruited rider %d", best.rider_id)
    return best


class OrderManager:
    """Creates, dispatches and reports on orders.

    Args:
        planner (PathPlanner | None): Path planner used for distance estimates.
    """

    def __init__(self, planner=None):
        """Initialize the manager.

        Args:
            planner (PathPlanner | None): Optional planner instance.
        """
        self.planner = planner or _planner

    def create_order(self, values):
        """Create an order from four integer coordinates.

        Args:
            values (list[int]): ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            Order: The new order.

        Raises:
            ValueError: If the input is malformed or out of range.
        """
        if len(values) != 4:
            raise ValueError("an order requires exactly 4 coordinates")
        return Order((values[0], values[1]), (values[2], values[3]))

    def dispatch(self, order):
        """Assign an order to the best rider.

        Args:
            order (Order): Order to dispatch.

        Returns:
            tuple[Rider, bool]: The assigned rider and whether a new rider
            was recruited for this order.
        """
        before = len(globalvar.get_value("riders") or [])
        rider = find_best_rider_for_order(order)
        recruited = len(globalvar.get_value("riders") or []) > before
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        order.distance = self.planner.path_length(
            order.res_pos, self.planner.plan(order.res_pos, order.cus_pos))
        history = globalvar.get_value("orders")
        if history is None:
            history = []
            globalvar.set_value("orders", history)
        history.append(order)
        logger.info("order %d assigned to rider %d", order.id, rider.rider_id)
        return rider, recruited

    @staticmethod
    def completed_orders():
        """Return all delivered orders.

        Returns:
            list[Order]: Orders with status "completed".
        """
        return [o for o in globalvar.get_value("orders") or []
                if o.status == "completed"]
