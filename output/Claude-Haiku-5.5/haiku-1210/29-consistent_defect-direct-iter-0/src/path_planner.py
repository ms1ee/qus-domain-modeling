"""Grid-based path planning on the 800x800 street network.

The map is divided into 100x100 cells. Streets are the grid lines, i.e. every
point whose x or y coordinate is a multiple of 100. Routes are built from
axis-aligned segments only, so every turn is a right-angle turn along a street.
Because riders never block one another, no two riders can wait on each other,
which makes the simulation deadlock-free by construction.
"""

from typing import Iterable, List, Sequence, Tuple

Point = Tuple[int, int]

CELL_SIZE = 100
MAP_SIZE = 800


class PathPlanner:
    """Computes street-following routes between grid points."""

    @staticmethod
    def is_on_street(point: Point) -> bool:
        """Return True if ``point`` lies on a street (grid line).

        Args:
            point: ``(x, y)`` coordinates.

        Returns:
            True when x or y is a multiple of ``CELL_SIZE``.
        """
        x, y = point
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def is_aligned(a: Point, b: Point) -> bool:
        """Return True if two points share an x or y coordinate.

        Such points are "directly above/below" or "directly beside" each other,
        which is the special case handled by straight-line movement.
        """
        return a[0] == b[0] or a[1] == b[1]

    @staticmethod
    def plan(start: Point, goal: Point) -> List[Point]:
        """Plan a right-angle route from ``start`` to ``goal``.

        If ``start`` lies on a horizontal street (its y is a multiple of
        ``CELL_SIZE``), the route goes horizontally first and then vertically.
        Otherwise the route goes vertically first, which stays on the vertical
        street that ``start`` must lie on.

        Args:
            start: Current position of the rider (must lie on a street).
            goal: Destination grid point.

        Returns:
            Ordered list of waypoints, excluding ``start``. The last waypoint is
            ``goal`` unless the rider is already there, in which case the list is
            empty.
        """
        sx, sy = start
        gx, gy = goal
        if sx == gx and sy == gy:
            return []

        if sy % CELL_SIZE == 0:
            corner = (gx, sy)
        else:
            corner = (sx, gy)

        waypoints: List[Point] = []
        previous: Point = (sx, sy)
        for point in (corner, (gx, gy)):
            if point != previous:
                waypoints.append(point)
                previous = point
        return waypoints

    @classmethod
    def plan_route(cls, start: Point, stops: Sequence[Point]) -> List[Point]:
        """Plan a continuous route visiting ``stops`` in order.

        Args:
            start: Starting position.
            stops: Destinations, e.g. ``[restaurant, customer]``.

        Returns:
            Concatenated waypoint list, excluding ``start``.
        """
        route: List[Point] = []
        current = start
        for stop in stops:
            leg = cls.plan(current, stop)
            route.extend(leg)
            if leg:
                current = leg[-1]
        return route

    @staticmethod
    def path_length(start: Point, waypoints: Iterable[Point]) -> int:
        """Return the total Manhattan length of a route.

        Args:
            start: Starting position.
            waypoints: Route points following ``start``.

        Returns:
            Sum of the axis-aligned distances between consecutive points.
        """
        total = 0
        current = start
        for point in waypoints:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = point
        return total
