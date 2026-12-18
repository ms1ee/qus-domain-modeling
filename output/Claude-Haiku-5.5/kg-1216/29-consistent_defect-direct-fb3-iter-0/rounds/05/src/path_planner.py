"""Grid-based path planning for riders.

The city is an 800x800 unit map divided into 100x100 unit cells.  Streets lie
on the grid lines (points where ``x`` or ``y`` is a multiple of 100).  Riders
always travel along streets, making right-angle turns at intersections.

Special cases handled here:

* Target directly above or below (or left/right of) the rider: straight-line
  movement along a single street.
* Multi-destination routes: the restaurant-to-customer leg is appended to the
  rider-to-restaurant leg so the whole trip is a single connected polyline.
* Deadlock avoidance: planning is deterministic and never waits on other
  riders, so riders may share street segments but can never block each other.
"""

import logging
import math

logger = logging.getLogger(__name__)

GRID_CELL = 100
MAP_SIZE = 800


class PathPlanner:
    """Stateless helper that computes street-following routes."""

    @staticmethod
    def is_on_street(x, y):
        """Return True if the point lies on a street (grid line).

        Args:
            x (int): X coordinate.
            y (int): Y coordinate.

        Returns:
            bool: True when ``x`` or ``y`` is a multiple of 100.
        """
        return x % GRID_CELL == 0 or y % GRID_CELL == 0

    @staticmethod
    def next_waypoint(x, y, tx, ty):
        """Return the next corner (or the target) on a street route.

        Movement is horizontal-first when on a horizontal street, otherwise
        vertical-first, so the route always follows streets.

        Args:
            x (int): Current X coordinate.
            y (int): Current Y coordinate.
            tx (int): Target X coordinate.
            ty (int): Target Y coordinate.

        Returns:
            tuple[int, int]: The next waypoint coordinates.
        """
        # Straight-line movement: target directly above/below or left/right.
        if x == tx or y == ty:
            return tx, ty
        # On a horizontal street: travel along it to the target column first.
        if y % GRID_CELL == 0:
            return tx, y
        # Otherwise on a vertical street: travel along it to the target row.
        return x, ty

    @classmethod
    def next_position(cls, x, y, tx, ty, speed):
        """Advance a position along the street route by up to ``speed`` units.

        Args:
            x (int): Current X coordinate.
            y (int): Current Y coordinate.
            tx (int): Target X coordinate.
            ty (int): Target Y coordinate.
            speed (int): Maximum distance travelled this tick.

        Returns:
            tuple[int, int]: New coordinates after the movement.
        """
        remaining = max(int(speed), 0)
        while remaining > 0 and (x, y) != (tx, ty):
            wx, wy = cls.next_waypoint(x, y, tx, ty)
            if x != wx:
                step = min(abs(wx - x), remaining)
                x += step if wx > x else -step
            else:
                step = min(abs(wy - y), remaining)
                y += step if wy > y else -step
            remaining -= step
        return x, y

    @classmethod
    def plan(cls, start, goal):
        """Compute the street route from ``start`` to ``goal``.

        Args:
            start (tuple[int, int]): Starting coordinates.
            goal (tuple[int, int]): Destination coordinates.

        Returns:
            list[tuple[int, int]]: Corner points from start to goal, inclusive.
        """
        x, y = start
        tx, ty = goal
        path = [(x, y)]
        while (x, y) != (tx, ty):
            x, y = cls.next_waypoint(x, y, tx, ty)
            path.append((x, y))
        return path

    @classmethod
    def plan_full_route(cls, start, restaurant, customer):
        """Plan the continuous route rider -> restaurant -> customer.

        Args:
            start (tuple[int, int]): Rider's current position.
            restaurant (tuple[int, int]): Pickup point.
            customer (tuple[int, int]): Delivery point.

        Returns:
            list[tuple[int, int]]: Connected polyline of corner points.
        """
        to_restaurant = cls.plan(start, restaurant)
        to_customer = cls.plan(restaurant, customer)
        return to_restaurant + to_customer[1:]

    @staticmethod
    def route_length(path):
        """Return the total Manhattan length of a polyline route.

        Args:
            path (list[tuple[int, int]]): Route points.

        Returns:
            int: Total distance in map units.
        """
        total = 0
        for (ax, ay), (bx, by) in zip(path, path[1:]):
            total += abs(ax - bx) + abs(ay - by)
        return total

    @staticmethod
    def estimate_ticks(length, speed):
        """Estimate the number of ticks needed to cover ``length`` units.

        Args:
            length (int): Route length in map units.
            speed (int): Speed in units per tick.

        Returns:
            int: Ceiling of ``length / speed`` (0 if speed is not positive).
        """
        if speed <= 0:
            return 0
        return int(math.ceil(length / speed))
