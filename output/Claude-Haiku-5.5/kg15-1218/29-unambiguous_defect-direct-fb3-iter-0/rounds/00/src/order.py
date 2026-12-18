"""Order assignment: rider selection, dispatch and route construction."""

import logging

import globalvar
from order_model import Order
from path_planner import PathPlanner
from rider import DELIVERING
import config

logger = logging.getLogger(__name__)


def find_best_rider_for_order(order):
    """Select the most suitable rider for an order.

    The score is the Manhattan distance from the rider's current position to
    the restaurant plus a load penalty for each order already queued. A
    lower score is better, so the nearest, least-loaded rider wins. Ties are
    broken by the lower rider ID.

    Args:
        order: The :class:`Order` to be assigned.

    Returns:
        Rider: The chosen rider (not yet assigned; the caller appends).

    Raises:
        LookupError: If no riders exist.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        raise LookupError("No riders available for assignment")
    penalty = config.get_setting("load_penalty")

    best = None
    best_score = None
    for rider in riders:
        distance = PathPlanner.manhattan(rider.position, order.res_pos)
        score = distance + penalty * len(rider.orders)
        if (best is None or score < best_score
                or (score == best_score and rider.rider_id < best.rider_id)):
            best = rider
            best_score = score
    logger.debug("Best rider for order %d: %d (score %s)", order.id,
                 best.rider_id, best_score)
    return best


def _orders_list():
    """Return the global order list, creating it if necessary."""
    orders = globalvar.get_value("orders")
    if orders is None:
        orders = []
        globalvar.set_value("orders", orders)
    return orders


class OrderManager:
    """Creates, dispatches and routes orders on behalf of the system."""

    def __init__(self, system):
        """Create a manager bound to a :class:`system.SystemManager`.

        Args:
            system: The system facade used for rider recruitment.
        """
        self.system = system

    def dispatch(self, order):
        """Assign an order to the best rider, recruiting one if needed.

        Args:
            order: The order to dispatch.

        Returns:
            tuple: ``(rider, new_rider_added)``.

        Raises:
            LookupError: If no rider exists and none can be recruited.
        """
        new_rider = False
        if not self.system.has_idle_rider():
            if self.system.recruit_rider() is not None:
                new_rider = True
        rider = find_best_rider_for_order(order)
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        return rider, new_rider

    def submit_order(self, res_pos, cus_pos):
        """Create an order and dispatch it.

        If dispatch fails, the order is removed again so the system state
        remains consistent.

        Args:
            res_pos: ``(x, y)`` restaurant position.
            cus_pos: ``(x, y)`` customer position.

        Returns:
            tuple: ``(order, rider, new_rider_added)``.

        Raises:
            ValueError: If the coordinates are invalid.
            LookupError: If no rider can serve the order.
        """
        order = Order(res_pos, cus_pos)
        orders = _orders_list()
        orders.append(order)
        try:
            rider, new_rider = self.dispatch(order)
        except Exception:
            if order in orders:
                orders.remove(order)
            raise
        return order, rider, new_rider

    def active_orders(self):
        """Return orders that have not yet been completed."""
        return [o for o in _orders_list() if o.status != Order.COMPLETED]

    def build_route(self, rider):
        """Build the full street route for a rider's queued orders.

        The route starts at the rider's current intersection and visits each
        restaurant and customer in queue order. A rider already delivering
        its first order skips that order's restaurant.

        Args:
            rider: The :class:`rider.Rider` whose route to compute.

        Returns:
            list: Ordered intersections forming the route, starting with the
            rider's current position.
        """
        planner = PathPlanner()
        current = PathPlanner.snap_to_intersection(rider.x, rider.y)
        stops = []
        for index, order in enumerate(rider.orders):
            if index == 0 and rider.state == DELIVERING:
                stops.append(order.cus_pos)
            else:
                stops.append(order.res_pos)
                stops.append(order.cus_pos)

        route = [current]
        here = current
        for stop in stops:
            route.extend(planner.plan(here, stop))
            here = stop
        return route
