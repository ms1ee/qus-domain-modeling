"""Order assignment and dispatch logic."""

import logging
import math

import globalvar
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

COORD_MIN = 0
COORD_MAX = 1000


def find_best_rider_for_order(order):
    """Choose the rider that should receive ``order``.

    The rider with the fewest active orders is preferred. Ties are broken by
    the Euclidean distance from the rider to the restaurant:
    ``sqrt((rider_x - restaurant_x)^2 + (rider_y - restaurant_y)^2)``.

    Args:
        order: The :class:`Order` to be assigned.

    Returns:
        The selected :class:`rider.Rider`, or None if no rider exists.
    """
    riders = globalvar.get_value("riders") or []
    if not riders:
        return None
    rx, ry = order.res_pos

    def sort_key(rider):
        load = rider.active_order_count()
        distance = math.sqrt((rider.x - rx) ** 2 + (rider.y - ry) ** 2)
        return (load, distance, rider.rider_id)

    return min(riders, key=sort_key)


class OrderManager:
    """Creates orders, assigns them to riders and estimates routes."""

    def __init__(self, system):
        """Create the manager.

        Args:
            system: The :class:`system.SystemManager` used for recruitment.
        """
        self.system = system
        self.planner = PathPlanner()
        self.pending = []

    @property
    def orders(self):
        """All orders created in this session."""
        return globalvar.get_value("orders")

    @staticmethod
    def _validate_point(point, label):
        """Validate a coordinate pair; raise ValueError when out of range."""
        x, y = point
        for name, value in (("x", x), ("y", y)):
            if not isinstance(value, int) or isinstance(value, bool):
                raise ValueError("%s %s must be an integer" % (label, name))
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValueError("%s %s must be in range %d-%d"
                                 % (label, name, COORD_MIN, COORD_MAX))

    def create_order(self, res_xy, cus_xy, tick=None):
        """Create an order and place it in the pending queue.

        Args:
            res_xy: Restaurant coordinates ``(x, y)``.
            cus_xy: Customer coordinates ``(x, y)``.
            tick: Creation tick. Defaults to the current global tick.

        Returns:
            The new :class:`Order`.

        Raises:
            ValueError: If a coordinate is not an integer in range.
        """
        self._validate_point(res_xy, "Restaurant")
        self._validate_point(cus_xy, "Customer")
        if tick is None:
            tick = globalvar.get_value("tick", 0)
        order = Order(res_xy, cus_xy, start_time=tick)
        self.orders.append(order)
        self.pending.append(order)
        logger.info("Order %d created: %s -> %s", order.id,
                    order.res_pos, order.cus_pos)
        return order

    def dispatch_pending(self):
        """Assign every pending order to the best available rider.

        Recruitment is considered before each assignment. Orders that cannot
        be assigned (no riders at all) remain pending.

        Returns:
            List of ``(order, rider)`` tuples that were assigned.
        """
        assignments = []
        for order in list(self.pending):
            self.system.recruit_if_needed(len(self.pending))
            rider = find_best_rider_for_order(order)
            if rider is None:
                break
            rider.orders.append(order)
            order.assign_to(rider.rider_id)
            self.pending.remove(order)
            rider.accept_new_orders()
            logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
            assignments.append((order, rider))
        return assignments

    def submit_order(self, res_xy, cus_xy):
        """Create an order, recruit if needed, and assign it.

        Args:
            res_xy: Restaurant coordinates ``(x, y)``.
            cus_xy: Customer coordinates ``(x, y)``.

        Returns:
            Dict with keys:
                "order": the created :class:`Order`,
                "res_grid": restaurant grid point,
                "cus_grid": customer grid point,
                "new_rider": newly recruited rider or None,
                "rider": assigned rider or None (order still pending).
        """
        riders = globalvar.get_value("riders")
        before = len(riders)
        order = self.create_order(res_xy, cus_xy)
        assignments = self.dispatch_pending()
        assigned_rider = None
        for assigned_order, rider in assignments:
            if assigned_order is order:
                assigned_rider = rider
        new_rider = riders[-1] if len(riders) > before else None
        return {
            "order": order,
            "res_grid": order.res_pos,
            "cus_grid": order.cus_pos,
            "new_rider": new_rider,
            "rider": assigned_rider,
        }

    def estimate_route(self, rider, order):
        """Estimate the rider's route: current position -> restaurant -> customer.

        Args:
            rider: The rider that will serve the order.
            order: The order.

        Returns:
            Tuple ``(points, distance)`` where ``points`` is the densified
            route for drawing and ``distance`` is the total length in units.
        """
        leg_to_restaurant = self.planner.plan_route(rider.position, order.res_pos)
        leg_to_customer = self.planner.plan_route(order.res_pos, order.cus_pos)
        waypoints = leg_to_restaurant + leg_to_customer
        points = self.planner.densify(rider.position, waypoints)
        distance = self.planner.path_length(rider.position, waypoints)
        return points, distance
