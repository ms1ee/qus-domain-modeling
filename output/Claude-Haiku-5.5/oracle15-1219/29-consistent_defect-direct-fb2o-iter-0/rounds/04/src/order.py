"""Order management: creation, distance-first assignment, completion support."""

import logging
import math
from typing import List, Optional, Sequence, Tuple

import globalvar
from order_model import COORD_MAX, COORD_MIN, Order
from path_planner import PathPlanner
from rider import IDLE, Rider
from system import SystemManager

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the rider that should serve ``order``.

    Strategy (distance-first): the rider with the smallest Euclidean distance
    ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)`` to the
    restaurant wins. Ties are broken by the smaller number of active orders.

    Args:
        order: The order that needs a rider.

    Returns:
        The chosen Rider, or ``None`` if no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    rx, ry = order.res_pos
    best: Optional[Rider] = None
    best_key: Optional[Tuple[float, int]] = None
    for rider in riders:
        distance = math.sqrt((rider.x - rx) ** 2 + (rider.y - ry) ** 2)
        key = (distance, rider.active_order_count())
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates orders, dispatches pending orders and reports routes/ETAs."""

    def __init__(self) -> None:
        """Create the manager; it operates on the global order and rider state."""
        self.system = SystemManager()

    @staticmethod
    def validate_coordinates(values: Sequence[int]) -> Tuple[int, int, int, int]:
        """Validate the four-integer order input.

        Args:
            values: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The validated tuple.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if len(values) != 4:
            raise ValueError("exactly four coordinates are required")
        for value in values:
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError("coordinates must be integers")
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValueError(f"coordinate {value} out of range {COORD_MIN}-{COORD_MAX}")
        return int(values[0]), int(values[1]), int(values[2]), int(values[3])

    def create_order(self, values: Sequence[int]) -> Tuple[Order, Optional[Rider]]:
        """Create an order from user input, recruit if needed and dispatch it.

        Args:
            values: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            A tuple ``(order, new_rider)``. ``new_rider`` is the rider recruited
            for this order, or ``None``.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        rx, ry, cx, cy = self.validate_coordinates(values)
        order = Order((rx, ry), (cx, cy))
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        orders.append(order)
        new_rider = self.system.maybe_recruit()
        self.dispatch_pending()
        logger.info("Order %d created (rider recruited: %s)", order.id, new_rider is not None)
        return order, new_rider

    def dispatch_pending(self) -> int:
        """Assign every pending order to the best available rider.

        Recruitment is re-evaluated before each assignment. Orders stay
        pending only when no rider exists and none can be recruited.

        Returns:
            The number of orders assigned during this call.
        """
        assigned = 0
        while True:
            pending = self.pending_orders()
            if not pending:
                break
            idle = sum(1 for r in globalvar.get_value("riders") or [] if r.state == IDLE)
            if len(pending) > idle:
                self.system.maybe_recruit()
            order = pending[0]
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            try:
                order.assign_to(rider.rider_id)
            except ValueError:
                logger.exception("Failed to assign order %d", order.id)
                break
            assigned += 1
        return assigned

    @staticmethod
    def pending_orders() -> List[Order]:
        """Return all orders still waiting for a rider, in creation order."""
        return [o for o in globalvar.get_value("orders") or [] if o.status == "pending"]

    @staticmethod
    def active_orders() -> List[Order]:
        """Return all orders that are not yet completed."""
        return [o for o in globalvar.get_value("orders") or [] if o.status != "completed"]

    @staticmethod
    def get_order(order_id: int) -> Optional[Order]:
        """Return the order with ``order_id`` or ``None``."""
        for order in globalvar.get_value("orders") or []:
            if order.id == order_id:
                return order
        return None

    @staticmethod
    def route_for(rider: Rider, order: Order) -> List[Tuple[int, int]]:
        """Return the street route: rider -> restaurant -> customer."""
        return PathPlanner.route([rider.position, order.res_pos, order.cus_pos])

    @staticmethod
    def eta_ticks(rider: Rider, order: Order) -> int:
        """Estimate ticks needed to finish ``order`` (excluding queued orders)."""
        to_restaurant = PathPlanner.steps_needed(rider.position, order.res_pos, rider.speed)
        to_customer = PathPlanner.steps_needed(order.res_pos, order.cus_pos, rider.speed)
        return to_restaurant + to_customer
