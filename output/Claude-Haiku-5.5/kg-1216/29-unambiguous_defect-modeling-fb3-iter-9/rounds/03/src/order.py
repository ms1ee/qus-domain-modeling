"""Order creation, distance-first rider assignment and dispatch logic."""

import logging
from typing import Any, List, Optional, Sequence, Tuple

import globalvar
from order_model import Order, validate_order_input
from path_planner import PathPlanner, manhattan
from rider import Rider

LOAD_PENALTY = 300
"""Distance-equivalent penalty added for each order a rider already carries."""

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the most suitable rider for an order.

    The score is the Manhattan distance from the rider's current position to
    the restaurant, plus a load penalty per already-assigned order. Lower
    scores win; ties are broken by the lower rider ID. This is distance-first
    while still balancing load among busy riders.

    Args:
        order: The order to be assigned.

    Returns:
        The best :class:`Rider`, or None if no riders exist.
    """
    riders: List[Rider] = globalvar.get_value("riders") or []
    if not riders:
        return None
    target = order.restaurant_pos
    best: Optional[Rider] = None
    best_key: Optional[Tuple[int, int]] = None
    for rider in riders:
        distance = manhattan(rider.position, target)
        score = distance + LOAD_PENALTY * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates orders, assigns them to riders and tracks order history.

    Attributes:
        system: The owning :class:`system.SystemManager` used for recruitment.
        planner: Path planner used for route calculations.
    """

    def __init__(self, system: Any) -> None:
        """Create an order manager.

        Args:
            system: The system manager that provides rider recruitment.
        """
        self.system = system
        self.planner = PathPlanner()

    @property
    def orders(self) -> List[Order]:
        """All orders created so far (global order history)."""
        return globalvar.get_value("orders")

    def create_order(self, restaurant_pos: Sequence[int], customer_pos: Sequence[int]) -> Order:
        """Validate the coordinates and create a new order.

        Args:
            restaurant_pos: ``[restaurant_x, restaurant_y]``.
            customer_pos: ``[customer_x, customer_y]``.

        Returns:
            The newly created :class:`Order`.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        validate_order_input(list(restaurant_pos) + list(customer_pos))
        order = Order(restaurant_pos, customer_pos)
        self.orders.append(order)
        logger.info("Created order %d", order.id)
        return order

    def dispatch(self, order: Order) -> Tuple[Rider, bool]:
        """Assign an order to the best rider, recruiting one if all are busy.

        Args:
            order: An order created by :meth:`create_order`.

        Returns:
            Tuple ``(rider, is_new_rider)``.

        Raises:
            RuntimeError: If no rider can serve the order.
        """
        recruited = self.system.ensure_capacity()
        rider = find_best_rider_for_order(order)
        if rider is None:
            order.status = "cancelled"
            if order in self.orders:
                self.orders.remove(order)
            raise RuntimeError("No rider available and recruitment is not possible")
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Dispatched order %d to rider %d", order.id, rider.rider_id)
        return rider, recruited is not None
