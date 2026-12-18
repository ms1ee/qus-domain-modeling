"""Order assignment: closest-rider selection with load balancing and the order manager."""

from __future__ import annotations

import logging

import globalvar
from order_model import Order
from path_planner import PathPlanner
from rider import Rider
from system import try_recruit_rider

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order: Order) -> Rider:
    """Choose the best rider for an order.

    Strategy: closest rider first. Each rider's score is its Manhattan distance
    to the restaurant plus a penalty per already-assigned order, so busy riders
    only win when they are clearly closer (load balancing). Ties go to the
    lower rider ID.

    Args:
        order: The order needing a rider.

    Returns:
        The selected Rider, or None if no riders exist.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        logger.warning("No riders available for order %d", order.id)
        return None
    penalty = int(globalvar.get_value("config")["load_penalty"])

    def score(rider: Rider) -> tuple[int, int]:
        distance = PathPlanner.manhattan(rider.position, order.res_pos)
        return (distance + penalty * len(rider.orders), rider.rider_id)

    best = min(riders, key=score)
    logger.info("Order %d -> rider %d (score %d)", order.id, best.rider_id, score(best)[0])
    return best


class OrderManager:
    """Creates, dispatches and tracks orders."""

    def create_order(self, res_pos: tuple[int, int], cus_pos: tuple[int, int]) -> Order:
        """Create an order and add it to the global order history.

        Args:
            res_pos: Restaurant (x, y) in 0-800.
            cus_pos: Customer (x, y) in 0-800.

        Returns:
            The new Order.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        return order

    def dispatch(self, order: Order) -> tuple[Rider, bool]:
        """Assign an order to the best rider, recruiting one first if affordable.

        Args:
            order: Order to dispatch.

        Returns:
            Tuple of (assigned rider, whether a new rider was added).

        Raises:
            RuntimeError: If no rider is available; the order is marked rejected.
        """
        new_rider = try_recruit_rider()
        rider = find_best_rider_for_order(order)
        if rider is None:
            order.status = "rejected"
            raise RuntimeError("No rider is available to take this order "
                               "(funds are below the hiring threshold)")
        order.assign_to(rider.rider_id)
        rider.accept_order(order)
        return rider, new_rider is not None
