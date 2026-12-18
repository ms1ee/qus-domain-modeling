"""Order assignment: best-rider selection and the order manager."""

import logging
from typing import Any, Dict, List, Optional, Tuple

try:
    from . import globalvar
    from .config import MAX_ORDERS_PER_RIDER, ORDER_LOAD_PENALTY
    from .order_model import Order, validate_coordinate, to_grid_point
    from .path_planner import PathPlanner
    from .rider import Rider
    from .system import SystemManager
except ImportError:  # pragma: no cover - executed when run as top-level module
    import globalvar
    from config import MAX_ORDERS_PER_RIDER, ORDER_LOAD_PENALTY
    from order_model import Order, validate_coordinate, to_grid_point
    from path_planner import PathPlanner
    from rider import Rider
    from system import SystemManager

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the most suitable rider for an order.

    The primary criterion is the street distance from the rider to the
    restaurant (distance-first). A load penalty per already-assigned order
    balances work between riders. Riders already holding the maximum number
    of orders are skipped.

    Args:
        order: The order needing a rider.

    Returns:
        The chosen Rider, or None if no rider can take the order.
    """
    riders = globalvar.get_value("riders") or []
    planner = PathPlanner()
    best: Optional[Rider] = None
    best_score: Optional[int] = None
    for rider in riders:
        if len(rider.orders) >= MAX_ORDERS_PER_RIDER:
            continue
        distance = planner.distance(rider.position, order.res_pos)
        score = distance + ORDER_LOAD_PENALTY * len(rider.orders)
        if best is None or score < best_score:
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates, assigns and tracks delivery orders."""

    def __init__(self) -> None:
        """Create an order manager bound to the global state."""
        self.planner = PathPlanner()
        self.system = SystemManager()

    def create_order(self, values: List[Any]) -> Order:
        """Create an order from ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Args:
            values: Four raw coordinates in the range 0-800.

        Returns:
            A new pending Order at grid cell centres.

        Raises:
            ValueError: If the count or values are invalid.
        """
        if len(values) != 4:
            raise ValueError("an order needs exactly 4 coordinates")
        rx, ry, cx, cy = (validate_coordinate(v) for v in values)
        return Order(to_grid_point(rx, ry), to_grid_point(cx, cy))

    def dispatch(self, order: Order) -> Tuple[Rider, bool]:
        """Assign an order to the best rider, recruiting one if necessary.

        Args:
            order: Pending order to assign.

        Returns:
            Tuple ``(rider, new_rider_added)``.

        Raises:
            RuntimeError: If no rider is available and none can be recruited.
        """
        new_rider = self.system.ensure_capacity()
        rider = find_best_rider_for_order(order)
        if rider is None:
            raise RuntimeError("no rider is available and none can be recruited (check funds)")

        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        route = self.planner.plan_multi(rider.position, [order.res_pos, order.cus_pos])
        order.distance = self.planner.path_length(rider.position, route)

        orders: List[Order] = globalvar.get_value("orders")
        orders.append(order)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider, new_rider

    def list_orders(self) -> List[Order]:
        """Return all orders created in this session (including completed)."""
        return list(globalvar.get_value("orders") or [])

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [o for o in self.list_orders() if o.status != "completed"]

    def summary(self) -> Dict[str, int]:
        """Return counts of orders grouped by status."""
        counts: Dict[str, int] = {}
        for order in self.list_orders():
            counts[order.status] = counts.get(order.status, 0) + 1
        return counts
