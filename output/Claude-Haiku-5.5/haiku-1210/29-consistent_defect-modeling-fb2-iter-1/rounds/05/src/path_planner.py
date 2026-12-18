"""Grid-based path planning for food delivery riders.

The map is an 800x800 coordinate system divided into 100x100 cells. Grid
lines located at multiples of 100 are streets. Riders move along streets
using right-angle turns, which means that every route is composed of
straight horizontal and vertical segments that lie on street lines.
"""

import logging
import math

logger = logging.getLogger(__name__)

STREET_SPACING = 100
MAP_SIZE = 800


class PathPlanner:
    """Compute and execute street-priority routes on the grid map.

    Attributes:
        prioritizeStreets: When True, movement is restricted to street lines
            whenever possible.
    """

    def __init__(self, prioritize_streets=True):
        """Create a path planner.

        Args:
            prioritize_streets: Whether street-aligned movement is preferred.
        """
        self.prioritizeStreets = prioritize_streets

    @staticmethod
    def is_on_street(x, y):
        """Return True when the point lies on a street grid line.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            True if x or y is a multiple of the street spacing.
        """
        return x % STREET_SPACING == 0 or y % STREET_SPACING == 0

    def step(self, x, y, tx, ty, speed):
        """Advance a rider by at most ``speed`` units toward a target.

        Movement is horizontal along the current street first, then vertical
        along the target column. If the rider is off a street line it is
        first aligned to the nearest street. Movement never overshoots the
        target.

        Special case: when the rider is directly above or below the target
        (same x, different y) the returned ``special_case`` flag is True.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            tx: Target X coordinate.
            ty: Target Y coordinate.
            speed: Maximum distance to travel this tick.

        Returns:
            Tuple ``(new_x, new_y, special_case)``.

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")

        special_case = x == tx and y != ty
        remaining = speed

        while remaining > 0 and (x, y) != (tx, ty):
            if x != tx and y % STREET_SPACING == 0:
                # Horizontal movement along a street.
                delta = min(remaining, abs(tx - x))
                x += delta if tx > x else -delta
                remaining -= delta
            elif y != ty and x % STREET_SPACING == 0:
                # Vertical movement along a street.
                delta = min(remaining, abs(ty - y))
                y += delta if ty > y else -delta
                remaining -= delta
            else:
                # Off-street position: align to the nearest street line.
                nearest_y = round(y / STREET_SPACING) * STREET_SPACING
                if nearest_y == y:
                    logger.debug("Path blocked at (%s, %s)", x, y)
                    break
                delta = min(remaining, abs(nearest_y - y))
                y += delta if nearest_y > y else -delta
                remaining -= delta

        return x, y, special_case

    def build_route(self, start, goal):
        """Build an L-shaped street route from ``start`` to ``goal``.

        Args:
            start: Tuple ``(x, y)`` of the starting point.
            goal: Tuple ``(x, y)`` of the destination.

        Returns:
            List of waypoints including start and goal.
        """
        sx, sy = start
        gx, gy = goal
        points = [(sx, sy)]
        corner = (gx, sy)
        if corner != points[-1]:
            points.append(corner)
        if (gx, gy) != points[-1]:
            points.append((gx, gy))
        return points

    def build_order_route(self, start, restaurant, customer):
        """Build a continuous route: rider -> restaurant -> customer.

        Args:
            start: Current rider position ``(x, y)``.
            restaurant: Restaurant grid position ``(x, y)``.
            customer: Customer grid position ``(x, y)``.

        Returns:
            Combined list of waypoints without duplicated junctions.
        """
        first_leg = self.build_route(start, restaurant)
        second_leg = self.build_route(restaurant, customer)
        return first_leg + second_leg[1:]

    @staticmethod
    def route_length(points):
        """Return the total Manhattan length of a waypoint list.

        Args:
            points: List of ``(x, y)`` waypoints.

        Returns:
            Total travelled distance in map units.
        """
        total = 0
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            total += abs(x2 - x1) + abs(y2 - y1)
        return total

    def estimate_ticks(self, points, speed):
        """Estimate the number of ticks needed to travel a route.

        Args:
            points: List of waypoints.
            speed: Rider speed in units per tick.

        Returns:
            Integer number of ticks (rounded up).
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        return math.ceil(self.route_length(points) / speed)
