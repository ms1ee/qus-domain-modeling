"""Order management: creation, rider assignment and the best-rider search."""

import logging
from typing import Optional, Sequence, Tuple

import config
from globalvar import get_value
from order_model import Order
from path_planner import PathPlanner
from rider import Rider
from system import SystemManager

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the most suitable rider for an order.

    The score combines the Manhattan distance from the rider to the
    restaurant with a load penalty per active order, so nearby riders are
    preferred while busy riders are discouraged (load balancing). The rider
    with the lowest score wins; ties go to the earlier rider in the list.

    Args:
        order: The order that needs a rider.

    Returns:
        The best Rider, or None if no riders exist.
    """
    best: Optional[Rider] = None
    best_score: Optional[int] = None
    for rider in get_value("riders") or []:
        distance = PathPlanner.manhattan(rider.position, order.res_pos)
        score = distance + config.LOAD_PENALTY * rider.load
        if best is None or score < best_score:
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates orders, assigns them to riders and tracks completion."""

    LABELS = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")

    def create_order(self, coords: Sequence[int]) -> Order:
        """Create an order from raw coordinates and register it.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``
                with integer values in 0-800.

        Returns:
            The newly created Order (with cell-centre positions).

        Raises:
            ValueError: If the coordinates are malformed or out of range.
        """
        if len(coords) != 4:
            raise ValueError("An order needs exactly 4 coordinates")
        for label, value in zip(self.LABELS, coords):
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{label} must be an integer")
            if not 0 <= value <= config.MAP_SIZE:
                raise ValueError(f"{label} must be within 0..{config.MAP_SIZE}")
        res_pos = (PathPlanner.cell_center(coords[0]), PathPlanner.cell_center(coords[1]))
        cus_pos = (PathPlanner.cell_center(coords[2]), PathPlanner.cell_center(coords[3]))
        order = Order(res_pos, cus_pos)
        get_value("orders").append(order)
        logger.info("Created %s", order)
        return order

    def assign_order(self, order: Order) -> Tuple[Rider, bool]:
        """Assign an order to the best available rider.

        Recruits a new rider first when no rider is idle and funds allow.

        Args:
            order: The pending order to assign.

        Returns:
            A tuple ``(rider, recruited)`` where ``recruited`` is True if a new
            rider was added for this order.

        Raises:
            RuntimeError: If no rider can take the order.
        """
        recruited = False
        if not SystemManager.has_idle_rider() and SystemManager.can_recruit():
            recruited = SystemManager.recruit_rider() is not None

        rider = find_best_rider_for_order(order)
        if rider is None:
            order.status = "rejected"
            raise RuntimeError("no rider is available and funds are insufficient to recruit one")

        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("Assigned order %s to rider %s", order.id, rider.rider_id)
        return rider, recruited
