"""Order management: creation, rider assignment and route estimation."""

import logging
import math

from globalvar import get_value
from order_model import Order, STATUS_COMPLETED, validate_coordinates
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

# Distance-equivalent penalty per order a rider already carries; it spreads
# work across riders (competitive load balancing) while keeping distance
# as the primary criterion.
LOAD_PENALTY = 400


def _manhattan(a, b):
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def find_best_rider_for_order(order):
    """Select the best rider for ``order`` (distance-first with load balancing).

    Each rider is scored by ``distance_to_restaurant + LOAD_PENALTY * active_orders``;
    the lowest score wins, ties are broken by rider id.

    Args:
        order (Order): The order to be assigned.

    Returns:
        Rider | None: The chosen rider, or ``None`` when no rider exists.
    """
    riders = get_value("riders") or []
    best = None
    best_key = None
    for rider in riders:
        distance = _manhattan((rider.x, rider.y), order.res_pos)
        score = distance + LOAD_PENALTY * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and tracks delivery orders.

    Attributes:
        system (SystemManager): Owning system (used for recruitment and time).
        planner (PathPlanner): Route planner used for distance estimation.
    """

    def __init__(self, system):
        """Create an order manager bound to ``system``."""
        self.system = system
        self.planner = PathPlanner()

    def create_order(self, coordinates):
        """Create, validate and assign a new order.

        Args:
            coordinates (sequence[int]): ``[restaurant_x, restaurant_y,
                customer_x, customer_y]``.

        Returns:
            tuple[Order, Rider, list[Rider]]: The order, the assigned rider and
            any riders recruited while processing the order.

        Raises:
            ValueError: If the coordinates are invalid.
            RuntimeError: If no rider is available.
        """
        values = validate_coordinates(coordinates)
        order = Order((values[0], values[1]), (values[2], values[3]))
        order.start_time = self.system.simulated_time
        new_riders = self.system.recruit_if_needed()
        rider = find_best_rider_for_order(order)
        if rider is None:
            raise RuntimeError("no rider is available to accept the order")
        self.assign(order, rider)
        get_value("orders").append(order)
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return order, rider, new_riders

    def assign(self, order, rider):
        """Attach ``order`` to ``rider`` and estimate its distance.

        An order is assigned by appending it to ``rider.orders``.
        """
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        points = self.build_route(rider, order)
        order.distance = self.planner.path_length((rider.x, rider.y), points[1:])

    def build_route(self, rider, order):
        """Return the full route rider -> restaurant -> customer.

        Args:
            rider (Rider): Rider whose current position is the start.
            order (Order): Order providing pickup and drop-off points.

        Returns:
            list[tuple[int, int]]: Route points starting at the rider position.
        """
        start = (rider.x, rider.y)
        points = [start]
        current = start
        for goal in (order.res_pos, order.cus_pos):
            points.extend(self.planner.plan(current, goal))
            current = goal
        return points

    @staticmethod
    def estimated_ticks(distance, speed):
        """Return the number of ticks needed to cover ``distance``."""
        if speed <= 0:
            return 0
        return int(math.ceil(distance / speed))

    @staticmethod
    def active_orders(orders):
        """Return orders that are not yet completed."""
        return [o for o in orders if o.status != STATUS_COMPLETED]
