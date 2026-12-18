"""Order assignment: distance-first rider selection and dispatch."""

import logging
from typing import List, Tuple

import globalvar
from order_model import Order
from pathplanner import PathPlanner, snap_to_lattice
from rider import STATE_IDLE, Rider
from system import SystemManager

logger = logging.getLogger(__name__)

_planner = PathPlanner()


def _manhattan(a: Tuple[int, int], b: Tuple[int, int]) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def find_best_rider_for_order(order: Order) -> Rider:
    """Choose the rider that should serve ``order``.

    Strategy (distance first, then load balancing):
        1. Prefer the nearest idle rider (no assigned orders) to the
           restaurant.
        2. If no rider is idle and funds allow, recruit a new rider and use it.
        3. Otherwise choose the rider with the fewest orders, then the
           nearest one.

    Args:
        order: The order to assign.

    Returns:
        The selected Rider. The caller appends the order to its list.

    Raises:
        RuntimeError: If there are no riders and no rider can be recruited.
    """
    manager = SystemManager()
    idle: List[Rider] = [
        rider
        for rider in manager.riders
        if rider.state == STATE_IDLE and not rider.orders
    ]
    if not idle:
        new_rider = manager.recruit_rider()
        if new_rider is not None:
            idle = [new_rider]

    if idle:
        return min(
            idle,
            key=lambda r: (
                _manhattan(r.position, order.res_pos),
                r.rider_id,
            ),
        )

    riders = manager.riders
    if not riders:
        raise RuntimeError(
            "no riders available and funds are insufficient to recruit one"
        )
    return min(
        riders,
        key=lambda r: (
            len(r.orders),
            _manhattan(r.position, order.res_pos),
            r.rider_id,
        ),
    )


class OrderManager:
    """Creates, dispatches and tracks orders."""

    def create_order(self, restaurant, customer) -> Order:
        """Create an order from validated coordinates.

        Args:
            restaurant: ``[x, y]`` restaurant location (0-800).
            customer: ``[x, y]`` customer location (0-800).

        Returns:
            A new Order with grid-centre locations.
        """
        return Order(
            restaurant,
            customer,
            created_tick=globalvar.get_value("tick", 0),
        )

    def dispatch(self, order: Order) -> Tuple[Rider, bool]:
        """Assign ``order`` to the best rider and plan its route.

        Args:
            order: The order to dispatch.

        Returns:
            A tuple ``(rider, new_rider_added)``.
        """
        manager = SystemManager()
        before = manager.rider_count
        rider = find_best_rider_for_order(order)
        added = manager.rider_count > before

        start = snap_to_lattice(rider.x, rider.y)
        pickup = _planner.plan(start, order.res_pos)
        delivery = _planner.plan(order.res_pos, order.cus_pos)
        order.route = pickup + delivery
        order.distance = _planner.path_length(start, order.route)

        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        self.history().append(order)
        logger.info(
            "order %s assigned to rider %s (distance %s, new rider=%s)",
            order.id,
            rider.rider_id,
            order.distance,
            added,
        )
        return rider, added

    @staticmethod
    def history() -> List[Order]:
        """Return the list of all orders created in this session."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders
