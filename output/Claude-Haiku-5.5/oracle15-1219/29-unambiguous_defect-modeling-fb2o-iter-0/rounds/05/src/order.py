"""Order dispatch: rider selection, order creation and assignment."""

import logging
import math
from typing import Any, Dict, List, Optional, Sequence

import config
import globalvar
from grid_map import Map, Point
from order_model import Order
from path_planner import PathPlanner
from rider import IDLE, Rider
from system import SystemManager

logger = logging.getLogger("dispatch.order")

_MAP = Map()


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the most suitable rider for an order.

    The score combines the Manhattan distance from the rider to the
    restaurant's street access point, a penalty for every order the rider
    already holds (load balancing), and a penalty for riders that are not
    idle. The lowest score wins; ties go to the lower rider ID.

    Args:
        order: The order that needs a rider.

    Returns:
        The best Rider, or None when no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    target = _MAP.road_access(order.restaurant_pos)
    best: Optional[Rider] = None
    best_key = None
    for rider in riders:
        distance = abs(rider.x - target[0]) + abs(rider.y - target[1])
        score = distance + len(rider.orders) * config.LOAD_PENALTY
        if rider.state != IDLE:
            score += config.BUSY_PENALTY
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best, best_key = rider, key
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        system: The SystemManager used for recruitment and order storage.
        planner: PathPlanner used for route computations.
        map: The grid map.
        pending: Orders waiting for an available rider.
    """

    def __init__(self, system: SystemManager) -> None:
        self.system = system
        self.planner = PathPlanner(system.map)
        self.map = self.planner.map
        self.pending: List[Order] = []

    def create_order(self, restaurant_xy: Sequence[int],
                     customer_xy: Sequence[int]) -> Dict[str, Any]:
        """Create an order, recruit if needed and assign it to a rider.

        Args:
            restaurant_xy: Restaurant coordinates (x, y), range 0-800.
            customer_xy: Customer coordinates (x, y), range 0-800.

        Returns:
            Dictionary with keys: order, restaurant, customer, new_rider,
            rider (None when queued), route (list of nodes or None) and
            eta_ticks (int or None).
        """
        restaurant = self.map.cell_center(int(restaurant_xy[0]), int(restaurant_xy[1]))
        customer = self.map.cell_center(int(customer_xy[0]), int(customer_xy[1]))
        order = Order(restaurant, customer)

        res_access = self.map.road_access(restaurant)
        cus_access = self.map.road_access(customer)
        stop_path = self.planner.plan_route(res_access, cus_access)
        if stop_path is not None:
            order.distance = PathPlanner.path_length(stop_path)
        else:
            order.distance = abs(res_access[0] - cus_access[0]) + abs(res_access[1] - cus_access[1])

        self.system.orders.append(order)
        logger.info("Order %d created: restaurant %s customer %s",
                    order.id, restaurant, customer)

        new_rider = self._ensure_available_rider()
        rider = find_best_rider_for_order(order)

        route: Optional[List[Point]] = None
        eta: Optional[int] = None
        if rider is None:
            self.pending.append(order)
            logger.info("Order %d queued: no rider available", order.id)
        else:
            self.attach(order, rider)
            route = self._full_route(rider.position, res_access, cus_access)
            eta = math.ceil(PathPlanner.path_length(route) / max(rider.speed, 1))

        return {
            "order": order,
            "restaurant": restaurant,
            "customer": customer,
            "new_rider": new_rider,
            "rider": rider,
            "route": route,
            "eta_ticks": eta,
        }

    def attach(self, order: Order, rider: Rider) -> None:
        """Assign an order to a rider by appending it to the rider's orders.

        Args:
            order: The order to assign.
            rider: The receiving rider.
        """
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        rider.log_event("accepted_order", order.id)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)

    def retry_pending(self) -> int:
        """Try to assign queued orders.

        Returns:
            The number of orders assigned during this call.
        """
        assigned = 0
        for order in list(self.pending):
            self._ensure_available_rider()
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            self.attach(order, rider)
            self.pending.remove(order)
            assigned += 1
        return assigned

    def completed_orders(self) -> List[Order]:
        """Return all orders that have been delivered."""
        return [order for order in self.system.orders if order.status == "completed"]

    def _ensure_available_rider(self) -> Optional[Rider]:
        """Recruit a rider when no idle rider is available.

        Returns:
            The newly recruited Rider, or None.
        """
        if any(r.state == IDLE and not r.orders for r in self.system.riders):
            return None
        return self.system.recruit_rider()

    def _full_route(self, start: Point, res_access: Point, cus_access: Point) -> List[Point]:
        """Build the combined route: start -> restaurant -> customer."""
        first = self.planner.plan_route(start, res_access) or [start]
        second = self.planner.plan_route(res_access, cus_access) or [res_access, cus_access]
        return first + second[1:]
