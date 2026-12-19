"""Order dispatch: distance-first rider selection and order assignment."""

import logging
from typing import List, Tuple

import config
import globalvar
from grid import GridMap
from order_model import Order
from path_planner import PathPlanner
from rider import Rider
from system import SystemManager

logger = logging.getLogger("dispatch.order")

_PLANNER = PathPlanner(GridMap())
Point = Tuple[int, int]


def _riders() -> List[Rider]:
    """Return the current rider list from the global store."""
    return globalvar.get_value("riders", [])


def _score(rider: Rider, order: Order) -> float:
    """Return the assignment cost of giving ``order`` to ``rider`` (lower is better).

    The cost is the street distance from the rider to the restaurant plus a
    penalty for each order the rider already carries, which balances load.
    """
    pickup = _PLANNER.distance((rider.x, rider.y), order.res_pos)
    return pickup + config.LOAD_PENALTY * len(rider.orders)


def find_best_rider_for_order(order: Order) -> Rider:
    """Select the most suitable rider for ``order``.

    Riders with spare capacity are preferred. Among them the rider with the
    lowest cost (distance to the restaurant plus load penalty) wins. If every
    rider is at capacity, the best rider overall is returned.

    Args:
        order: The order to be assigned.

    Returns:
        The chosen :class:`Rider`.

    Raises:
        LookupError: If no riders exist.
    """
    riders = _riders()
    if not riders:
        raise LookupError("no riders are available")
    candidates = [r for r in riders if len(r.orders) < config.MAX_ORDERS_PER_RIDER] or riders
    return min(candidates, key=lambda r: (_score(r, order), r.rider_id))


def planned_route(rider: Rider, order: Order) -> List[Point]:
    """Return the full route from the rider's position through restaurant to customer.

    Args:
        rider: The assigned rider.
        order: The order being delivered.

    Returns:
        Points starting at the rider's position, passing the restaurant and
        ending at the customer.
    """
    start = (rider.x, rider.y)
    route: List[Point] = [start]
    route.extend(_PLANNER.plan(start, order.res_pos))
    route.extend(_PLANNER.plan(order.res_pos, order.cus_pos))
    return route


class OrderManager:
    """Creates, assigns and lists orders."""

    def __init__(self, system: SystemManager = None) -> None:
        """Create an order manager.

        Args:
            system: Shared system manager used for recruitment. A new view is
                created if omitted.
        """
        self.system = system if system is not None else SystemManager()

    def create_order(self, res_pos: Point, cus_pos: Point) -> Order:
        """Create an order and register it in the global order list.

        Args:
            res_pos: Restaurant coordinates (0-800).
            cus_pos: Customer coordinates (0-800).

        Returns:
            The new :class:`Order`.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders", []).append(order)
        logger.info("Created order #%d", order.id)
        return order

    def assign_order(self, order: Order) -> Tuple[Rider, bool]:
        """Assign ``order`` to the best rider, recruiting one if necessary.

        Args:
            order: The order to assign.

        Returns:
            A tuple ``(rider, added)`` where ``added`` is True when a new rider
            was recruited for this order.

        Raises:
            RuntimeError: If no rider has capacity and recruitment is impossible.
        """
        added = False
        riders = _riders()
        if not any(len(r.orders) < config.MAX_ORDERS_PER_RIDER for r in riders):
            new_rider = self.system.recruit_rider()
            if new_rider is None:
                order.status = "rejected"
                raise RuntimeError(
                    "no rider has spare capacity and funds/capacity do not allow recruiting one"
                )
            added = True
        rider = find_best_rider_for_order(order)
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        order.distance = float(
            _PLANNER.distance((rider.x, rider.y), order.res_pos)
            + _PLANNER.distance(order.res_pos, order.cus_pos)
        )
        logger.info("Order #%d assigned to rider #%d", order.id, rider.rider_id)
        return rider, added

    def list_orders(self) -> List[Order]:
        """Return a copy of all orders created so far."""
        return list(globalvar.get_value("orders", []))

    def active_orders(self) -> List[Order]:
        """Return orders that are still in progress."""
        return [o for o in self.list_orders() if o.status not in ("completed", "rejected")]
