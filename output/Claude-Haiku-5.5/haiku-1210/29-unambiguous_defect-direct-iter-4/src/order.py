"""Order submission workflow and rider assignment.

Assignment strategy: among riders that still have capacity, choose the one
minimising ``distance_to_restaurant + load_penalty * assigned_orders``. This is
distance-first, with a load penalty that balances work between riders. When no
idle rider is available and funds allow, a new rider is recruited first.
"""

import logging
import math
from dataclasses import dataclass, field
from typing import List, Sequence, Tuple

import config
import globalvar
import system
from order_model import Order, validate_coordinates
from path_planner import PathPlanner, Point
from rider import IDLE, Rider

logger = logging.getLogger(__name__)


@dataclass
class OrderSubmission:
    """Result of submitting an order through the ``start`` workflow.

    Attributes:
        order: The created order.
        rider: The rider the order was assigned to.
        new_rider_added: True when a rider was recruited for this order.
        restaurant: Snapped restaurant grid point.
        customer: Snapped customer grid point.
        route: Full route points from the rider's position through restaurant
            and customer.
        speed: Speed of the assigned rider in units per tick.
        eta_ticks: Estimated number of ticks to complete the order.
    """

    order: Order
    rider: Rider
    new_rider_added: bool
    restaurant: Point
    customer: Point
    route: List[Point] = field(default_factory=list)
    speed: int = 0
    eta_ticks: int = 0


def find_best_rider_for_order(order: Order) -> Rider:
    """Select the most suitable rider for an order.

    Args:
        order: Order that needs a rider.

    Returns:
        The chosen rider. A new rider is recruited when no idle rider exists
        and funds allow.

    Raises:
        RuntimeError: If no rider exists and none can be recruited.
    """
    riders: List[Rider] = globalvar.get_value("riders") or []
    max_load = int(config.setting("max_orders_per_rider"))
    penalty = int(config.setting("load_penalty"))
    planner = PathPlanner()

    pool = [rider for rider in riders if len(rider.orders) < max_load]
    if not any(rider.state == IDLE for rider in pool):
        new_rider = system.recruit_rider()
        if new_rider is not None:
            pool.append(new_rider)
    if not pool:
        pool = list(globalvar.get_value("riders") or [])
    if not pool:
        raise RuntimeError("No riders available and recruitment is not possible.")

    def score(rider: Rider) -> Tuple[int, int]:
        distance = planner.manhattan(rider.position, order.res_pos)
        return distance + penalty * len(rider.orders), rider.rider_id

    best = min(pool, key=score)
    logger.info("Best rider for order %d is %d.", order.id, best.rider_id)
    return best


def _full_route(rider: Rider, order: Order) -> List[Point]:
    """Return the complete route from the rider's position through both stops."""
    planner = PathPlanner()
    start = (rider.x, rider.y)
    to_restaurant = planner.plan_route(start, order.res_pos)
    to_customer = planner.plan_route(order.res_pos, order.cus_pos)
    return [start] + to_restaurant + to_customer


def submit_order(coords: Sequence[object]) -> OrderSubmission:
    """Create an order from user coordinates and assign it to a rider.

    Args:
        coords: Four values [restaurant_x, restaurant_y, customer_x, customer_y].

    Returns:
        An OrderSubmission describing the assignment and route.

    Raises:
        ValueError: If the coordinates are invalid.
        RuntimeError: If no rider can serve the order.
    """
    values = validate_coordinates(list(coords))
    order = Order((values[0], values[1]), (values[2], values[3]))
    riders_before = len(globalvar.get_value("riders") or [])

    rider = find_best_rider_for_order(order)
    new_added = len(globalvar.get_value("riders") or []) > riders_before

    rider.orders.append(order)
    order.assign_to(rider.rider_id)
    history = globalvar.get_value("orders")
    if history is None:
        history = []
        globalvar.set_value("orders", history)
    history.append(order)

    rider.accept_pending()
    route = _full_route(rider, order)
    planner = PathPlanner()
    distance = planner.path_length(route[1:], route[0])
    speed = max(1, rider.speed)
    eta = int(math.ceil(distance / speed))
    logger.info("Order %d submitted; rider %d ETA %d ticks.", order.id, rider.rider_id, eta)
    return OrderSubmission(
        order=order,
        rider=rider,
        new_rider_added=new_added,
        restaurant=order.res_pos,
        customer=order.cus_pos,
        route=route,
        speed=speed,
        eta_ticks=eta,
    )
