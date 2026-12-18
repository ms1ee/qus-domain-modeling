"""Grid-based path planning for riders.

Routes are sequences of axis-aligned points that follow the street grid
(cell-centre lines). ``plan`` returns the full point sequence starting with the
start position, so the route can be stepped through directly. Straight-line
movement is used when the rider and the target share a row or column (the
"directly above or below" special case). Corners are chosen to avoid points
occupied by other riders. The restaurant and customer legs are merged into one
continuous route.
"""

import logging

LOGGER = logging.getLogger("dispatch.path")

EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED_CUSTOMER = "delivered_to_customer"


class PathPlanner:
    """Stateless helper that computes grid routes."""

    @staticmethod
    def plan(start, goal, occupied=None):
        """Plan an axis-aligned path from ``start`` to ``goal``.

        Args:
            start: Tuple ``(x, y)`` of the current position.
            goal: Tuple ``(x, y)`` of the target position.
            occupied: Optional set of points occupied by other riders.

        Returns:
            List of points ``(x, y)`` beginning with ``start`` and ending with
            ``goal``. Contains only ``start`` when the two points are equal.
        """
        sx, sy = start
        gx, gy = goal
        if (sx, sy) == (gx, gy):
            return [(sx, sy)]
        # Special case: target directly above/below or left/right of rider.
        if sx == gx or sy == gy:
            return [(sx, sy), (gx, gy)]

        occupied = occupied or set()
        horizontal_first = (gx, sy)
        vertical_first = (sx, gy)
        if horizontal_first in occupied and vertical_first not in occupied:
            corner = vertical_first
        else:
            corner = horizontal_first
        return [(sx, sy), corner, (gx, gy)]

    @classmethod
    def plan_order_route(cls, start, restaurant, customer, occupied=None):
        """Plan the continuous pickup-then-delivery route for one order.

        Args:
            start: Tuple ``(x, y)`` where the rider currently is.
            restaurant: Tuple ``(x, y)`` of the restaurant cell centre.
            customer: Tuple ``(x, y)`` of the customer cell centre.
            occupied: Optional set of points occupied by other riders.

        Returns:
            List of ``(x, y, event)`` tuples. ``event`` is None for ordinary
            waypoints, or one of the arrival event names on destinations.
            The starting position itself is not included.
        """
        route = []
        current = start
        legs = (
            (restaurant, EVENT_ARRIVED_MERCHANT),
            (customer, EVENT_DELIVERED_CUSTOMER),
        )
        for goal, event in legs:
            points = cls.plan(current, goal, occupied)[1:]
            if not points:
                points = [goal]
            for px, py in points[:-1]:
                route.append((px, py, None))
            last_x, last_y = points[-1]
            route.append((last_x, last_y, event))
            current = goal
        LOGGER.debug("Planned route from %s with %d waypoints", start, len(route))
        return route

    @staticmethod
    def route_length(start, points):
        """Return the total Manhattan length of a route.

        Args:
            start: Tuple ``(x, y)`` of the starting position.
            points: Iterable of waypoints ``(x, y)`` (event items allowed as
                extra tuple elements; only the first two are used).

        Returns:
            Sum of Manhattan distances between consecutive points.
        """
        total = 0
        prev = start
        for point in points:
            px, py = point[0], point[1]
            total += abs(px - prev[0]) + abs(py - prev[1])
            prev = (px, py)
        return total
