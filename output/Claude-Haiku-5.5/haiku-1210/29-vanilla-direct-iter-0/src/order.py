"""Order creation, assignment and routing.

``find_best_rider_for_order`` selects the closest rider by Euclidean distance
to the restaurant.  Ties are broken by fewer assigned orders, then by ID, to
balance load between riders.
"""

import logging
import math

import globalvar
from order_model import Order, validate_coordinate
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order):
    """Return the rider best suited to take ``order``.

    The score is the Euclidean distance from the rider to the restaurant:
    ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``.

    Args:
        order: Order to assign.

    Returns:
        The closest Rider, or None if there are no riders.
    """
    riders = globalvar.get_value("riders", []) or []
    if not riders:
        return None
    rx, ry = order.res_pos
    return min(
        riders,
        key=lambda r: (math.hypot(r.x - rx, r.y - ry), len(r.orders), r.rider_id),
    )


class OrderManager:
    """Create, assign and track orders."""

    def __init__(self, system):
        """Create an order manager.

        Args:
            system: SystemManager used for recruitment decisions.
        """
        self.system = system

    def create_order(self, coords):
        """Create an order from ``[res_x, res_y, cus_x, cus_y]``.

        Args:
            coords: Sequence of four integers in the range 0-800.

        Returns:
            The newly created Order, registered in the global order list.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        values = list(coords)
        if len(values) != 4:
            raise ValueError("an order requires exactly four coordinates")
        values = [validate_coordinate(v) for v in values]
        order = Order((values[0], values[1]), (values[2], values[3]))
        globalvar.get_value("orders").append(order)
        return order

    def assign_order(self, order):
        """Assign an order to the closest rider.

        Args:
            order: Order to assign.

        Returns:
            The rider that received the order.

        Raises:
            RuntimeError: If no rider is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            raise RuntimeError(
                "no rider available and funds "
                f"({self.system.funds}) are below the recruitment threshold "
                f"({self.system.recruit_threshold})"
            )
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def plan_route(self, rider, order):
        """Plan the route the rider will follow for ``order``.

        If the rider already has queued orders, the route starts at the last
        queued customer location.

        Args:
            rider: Assigned rider.
            order: Newly assigned order.

        Returns:
            Tuple ``(route_points, queued)``.
        """
        prior = [o for o in rider.orders if o is not order]
        if prior:
            start = prior[-1].cus_pos
            queued = True
        else:
            start = rider.position
            queued = False
        points = PathPlanner.plan(start, order.res_pos)
        points += PathPlanner.plan(order.res_pos, order.cus_pos)[1:]
        return points, queued

    def submit_order(self, coords):
        """Create, recruit for, assign and route a new order.

        Args:
            coords: Sequence ``[res_x, res_y, cus_x, cus_y]``.

        Returns:
            Dictionary with keys ``order``, ``rider``, ``new_rider``,
            ``route``, ``queued``, ``speed`` and ``estimated_ticks``.

        Raises:
            ValueError: If coordinates are invalid.
            RuntimeError: If no rider can serve the order.
        """
        order = self.create_order(coords)
        try:
            new_rider = self.system.recruit_if_needed()
            rider = self.assign_order(order)
        except Exception:
            globalvar.set_value(
                "orders", [o for o in globalvar.get_value("orders") if o is not order]
            )
            raise
        route, queued = self.plan_route(rider, order)
        length = PathPlanner.path_length(route)
        return {
            "order": order,
            "rider": rider,
            "new_rider": new_rider,
            "route": route,
            "queued": queued,
            "speed": rider.speed,
            "estimated_ticks": PathPlanner.estimated_ticks(length, rider.speed),
        }
