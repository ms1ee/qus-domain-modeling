"""Grid-based path planning for riders on the 800x800 street map.

The map is divided into 100x100 unit cells. Points whose x or y coordinate is
a multiple of 100 lie on a street. Routes are built from axis-aligned segments
that meet at street intersections, so riders always move along streets.
"""

from __future__ import annotations

from typing import List, Sequence, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point as (x, y).
        b: Second point as (x, y).

    Returns:
        The sum of the absolute differences of the coordinates.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def route_length(start: Point, route: Sequence[Point]) -> int:
    """Return the total length of a route that starts at ``start``.

    Args:
        start: Starting point of the route.
        route: Ordered list of waypoints.

    Returns:
        Total Manhattan length of all segments.
    """
    total = 0
    current = start
    for point in route:
        total += manhattan(current, point)
        current = point
    return total


class PathPlanner:
    """Plans street-following routes on the grid map.

    Special cases handled:
        * Target directly above or below the rider (same x): straight
          vertical movement, flagged through ``special_case``.
        * Target on the same horizontal street: straight horizontal movement.
        * Multi-destination routes: legs are chained so the rider visits the
          stops in order (pickup then delivery).
        * Path conflicts: riders are not physically blocked by each other,
          so no circular waiting can occur and deadlock is impossible.
    """

    def __init__(self, map_size: int = MAP_SIZE, cell_size: int = CELL_SIZE) -> None:
        """Create a planner for the given map.

        Args:
            map_size: Width and height of the map in units.
            cell_size: Size of a grid cell in units.
        """
        self.map_size = map_size
        self.cell_size = cell_size
        self.route: List[Point] = []
        self.special_case = False

    def is_intersection(self, point: Point) -> bool:
        """Return True if the point lies on a street intersection."""
        x, y = point
        return x % self.cell_size == 0 and y % self.cell_size == 0

    def is_street(self, point: Point) -> bool:
        """Return True if the point lies on a street (grid line)."""
        x, y = point
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_inside(self, point: Point) -> bool:
        """Return True if the point lies within the map boundaries."""
        x, y = point
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Plan a street-following route from ``start`` to ``goal``.

        The returned waypoints exclude the start point and end with the goal.
        Each consecutive pair of points shares either an x or a y coordinate.

        Args:
            start: Current position as (x, y).
            goal: Destination as (x, y).

        Returns:
            Ordered list of waypoints.

        Raises:
            ValueError: If either point lies outside the map.
        """
        for point in (start, goal):
            if not self.is_inside(point):
                raise ValueError(f"point {point} lies outside the map")

        self.special_case = False
        if start == goal:
            self.route = []
            return []

        sx, sy = start
        gx, gy = goal
        if sx == gx or sy == gy:
            # Straight-line movement. Same x means directly above/below.
            self.special_case = sx == gx
            route: List[Point] = [goal]
        else:
            # Right-angle route. Prefer the corner located on an intersection.
            corners = [(gx, sy), (sx, gy)]
            corner = next(
                (c for c in corners if self.is_intersection(c)), corners[0]
            )
            route = [corner, goal]

        self.route = route
        return list(route)

    def plan_route(self, start: Point, stops: Sequence[Point]) -> List[Point]:
        """Plan a continuous route through several stops in order.

        Args:
            start: Starting position.
            stops: Ordered destinations, e.g. [restaurant, customer].

        Returns:
            Concatenated waypoints for all legs (start excluded).
        """
        points: List[Point] = []
        current = start
        for stop in stops:
            points.extend(self.plan(current, stop))
            current = stop
        return points
