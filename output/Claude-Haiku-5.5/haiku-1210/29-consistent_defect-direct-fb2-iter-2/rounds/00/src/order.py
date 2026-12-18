"""Order creation, validation, assignment and completion handling."""

import logging
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import globalvar
from order_model import Order
from path_planner import INPUT_MAX, INPUT_MIN, PathPlanner, manhattan

logger = logging.getLogger("dispatch.order")


def validate_coordinates(values: Sequence[Any]) -> List[int]:
    """Validate the four input coordinates of an order.

    Args:
        values: Exactly four values ``[restaurant_x, restaurant_y,
            customer_x, customer_y]``; integers or digit strings.

    Returns:
        A list of four ints.

    Raises:
        ValueError: If the count, type or range of any value is invalid.
    """
    if len(values) != 4:
        raise ValueError(
            "Exactly four coordinates are required: "
            "restaurant_x restaurant_y customer_x customer_y"
        )
    result: List[int] = []
    for value in values:
        if isinstance(value, bool):
            raise ValueError(f"Coordinate '{value}' must be an integer")
        if isinstance(value, int):
            number = value
        elif isinstance(value, str):
            text = value.strip()
            body = text[1:] if text.startswith("-") else text
            if not body.isdigit():
                raise ValueError(f"Coordinate '{value}' must be an integer")
            number = int(text)
        else:
            raise ValueError(f"Coordinate '{value}' must be an integer")
        if not INPUT_MIN <= number <= INPUT_MAX:
            raise ValueError(
                f"Coordinate {number} is out of range "
                f"({INPUT_MIN}-{INPUT_MAX})"
            )
        result.append(number)
    return result


def find_best_rider_for_order(order: Order) -> Optional[Any]:
    """Select the best rider for ``order``.

    Strategy: distance first. The rider closest to the restaurant wins,
    measured by Manhattan distance (appropriate for a street grid). Ties are
    broken by the rider with the fewest current orders, then by rider ID.

    Args:
        order: The order to assign.

    Returns:
        The selected Rider, or None if no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    best = None
    best_key: Optional[Tuple[int, int, int]] = None
    for rider in riders:
        key = (
            manhattan(rider.position, order.res_pos),
            rider.active_order_count(),
            rider.rider_id,
        )
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks delivery orders.

    Args:
        system: The SystemManager used for rider recruitment.
    """

    def __init__(self, system: Any):
        self.system = system

    @staticmethod
    def all_orders() -> List[Order]:
        """Return every order created in this session."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    def create_order(self, coords: Sequence[Any]) -> Order:
        """Validate coordinates, build an Order and register it.

        Args:
            coords: Four raw coordinates.

        Returns:
            The newly created Order (coordinates already snapped to grid).
        """
        values = validate_coordinates(coords)
        order = Order(values[0:2], values[2:4])
        self.all_orders().append(order)
        logger.info("Order %d created: %s -> %s",
                    order.id, order.res_pos, order.cus_pos)
        return order

    def assign_order(self, order: Order) -> Tuple[Any, bool]:
        """Assign ``order`` to the best rider, recruiting one if needed.

        The order is placed in the pending list while recruitment is checked
        (pending orders > idle riders and funds >= threshold).

        Returns:
            Tuple ``(rider, new_rider_recruited)``.

        Raises:
            RuntimeError: If no rider can be found or recruited.
        """
        pending = globalvar.get_value("pending_orders")
        if pending is None:
            pending = []
            globalvar.set_value("pending_orders", pending)
        pending.append(order)
        try:
            new_rider = self.system.recruit_if_needed(len(pending)) is not None
            rider = find_best_rider_for_order(order)
        finally:
            if order in pending:
                pending.remove(order)
        if rider is None:
            raise RuntimeError(
                "No rider available and recruitment failed (insufficient funds)."
            )
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        return rider, new_rider

    def submit(self, coords: Sequence[Any]) -> Dict[str, Any]:
        """Create and assign an order from raw coordinates.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            A dictionary with keys: order, order_id, restaurant, customer,
            new_rider, rider_id, route, speed, distance, eta_ticks.

        Raises:
            ValueError: On invalid input.
            RuntimeError: If assignment is impossible.
        """
        order = self.create_order(coords)
        try:
            rider, new_rider = self.assign_order(order)
        except RuntimeError:
            self.all_orders().remove(order)
            raise
        route = PathPlanner.plan_multi(rider.position,
                                       [order.res_pos, order.cus_pos])
        total = PathPlanner.route_length(route)
        eta = math.ceil(total / rider.speed) if rider.speed > 0 else 0
        return {
            "order": order,
            "order_id": order.id,
            "restaurant": order.res_pos,
            "customer": order.cus_pos,
            "new_rider": new_rider,
            "rider_id": rider.rider_id,
            "route": route,
            "speed": rider.speed,
            "distance": total,
            "eta_ticks": eta,
        }
