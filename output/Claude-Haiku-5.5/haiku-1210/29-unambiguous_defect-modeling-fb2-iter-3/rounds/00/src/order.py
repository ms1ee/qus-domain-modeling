"""Order assignment: rider selection, recruitment trigger and order history."""

import logging
import math
from typing import Any, Dict, List, Optional

import globalvar
from order_model import Order
from path_planner import PathPlanner, manhattan
from rider import STATE_IDLE, Rider

LOGGER = logging.getLogger(__name__)
MAX_ORDERS_PER_RIDER = 3
LOAD_PENALTY = 200


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the most suitable rider for an order.

    The score is the Manhattan distance from the rider to the restaurant plus
    a load penalty for each order the rider already holds, so nearby idle
    riders win and busy riders are used for load balancing. Riders already
    holding ``MAX_ORDERS_PER_RIDER`` orders are skipped.

    Args:
        order: The order to be assigned.

    Returns:
        The best rider, or None when no rider can accept the order.
    """
    riders: List[Rider] = globalvar.get_value("riders", [])
    best: Optional[Rider] = None
    best_score = None
    for rider in riders:
        if len(rider.orders) >= MAX_ORDERS_PER_RIDER:
            continue
        distance = manhattan((rider.x, rider.y), order.res_pos)
        score = distance + LOAD_PENALTY * len(rider.orders)
        if best is None or score < best_score or (
            score == best_score and rider.rider_id < best.rider_id
        ):
            best = rider
            best_score = score
    return best


class OrderManager:
    """Creates, assigns and tracks orders.

    Attributes:
        system: The SystemManager used for recruitment and clock access.
    """

    def __init__(self, system: Any) -> None:
        """Create the order manager.

        Args:
            system: The SystemManager instance for this simulation.
        """
        self.system = system
        if globalvar.get_value("orders") is None:
            globalvar.set_value("orders", [])

    @property
    def orders(self) -> List[Order]:
        """All orders created so far, in creation order."""
        return globalvar.get_value("orders", [])

    def submit(self, res_pos, cus_pos) -> Dict[str, Any]:
        """Create an order, assign it to a rider and plan its route.

        A new rider is recruited when no rider is idle or when no suitable
        rider exists and the funds allow recruitment.

        Args:
            res_pos: Restaurant ``(x, y)`` in the 0-800 range.
            cus_pos: Customer ``(x, y)`` in the 0-800 range.

        Returns:
            A dict with keys ``order``, ``restaurant``, ``customer``,
            ``new_rider``, ``rider``, ``queued_ahead``, ``route``,
            ``distance`` and ``eta``.

        Raises:
            ValueError: If the coordinates are invalid.
            RuntimeError: If no rider is available and none can be recruited.
        """
        order = Order(res_pos, cus_pos)
        order.start_time = self.system.current_tick

        rider = find_best_rider_for_order(order)
        new_rider = False
        if rider is None or not self.system.has_idle_rider():
            recruited = self.system.recruit_rider()
            if recruited is not None:
                rider = recruited
                new_rider = True
        if rider is None:
            raise RuntimeError(
                "no rider is available and funds are insufficient to recruit one"
            )

        queued_ahead = len(rider.orders)
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        self.orders.append(order)
        LOGGER.info("order %s assigned to rider %s", order.id, rider.rider_id)

        route = self._plan_route(rider, order)
        eta = math.ceil(len(route) / rider.speed) if route else 0
        return {
            "order": order,
            "restaurant": order.res_pos,
            "customer": order.cus_pos,
            "new_rider": new_rider,
            "rider": rider,
            "queued_ahead": queued_ahead,
            "route": route,
            "distance": len(route),
            "eta": eta,
        }

    def _plan_route(self, rider: Rider, order: Order) -> List[tuple]:
        """Plan rider position -> restaurant -> customer as one route."""
        planner = PathPlanner()
        leg_pickup = planner.plan((rider.x, rider.y), order.res_pos)
        leg_delivery = planner.plan(order.res_pos, order.cus_pos)
        return leg_pickup + leg_delivery
