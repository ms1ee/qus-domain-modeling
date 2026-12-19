"""Grid-based path planning on the 8x8 cell map.

The map is an 800x800 coordinate system divided into 8x8 cells of 100x100
units. Points at integer hundreds (both coordinates multiples of 100) are
restaurant/customer locations; every other point is a road point that a
rider can occupy and traverse. Riders move in axis-aligned straight lines,
preferring a horizontal-then-vertical (L-shaped) route, and go straight
along a single row or column when the target is directly above, below, or
beside them (special case).
"""

from typing import List, Sequence, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = 8


class PathPlanner:
    """Stateless helper providing route computations on the grid."""

    @staticmethod
    def clamp(value: float) -> int:
        """Clamp a coordinate into the map range ``[0, MAP_SIZE]``.

        Args:
            value: Raw coordinate.

        Returns:
            Integer coordinate within the map bounds.
        """
        return max(0, min(MAP_SIZE, int(value)))

    @staticmethod
    def _nearest_hundred(value: float) -> int:
        """Snap one coordinate to the nearest integer hundred (ties go up)."""
        value = PathPlanner.clamp(value)
        snapped = ((value + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE
        return min(MAP_SIZE, snapped)

    @staticmethod
    def to_grid_point(x: float, y: float) -> Point:
        """Convert input coordinates to the nearest integer-hundred location.

        Used for restaurant and customer locations, which must be integer
        hundreds. Out-of-range values are clamped to the map boundary.

        Args:
            x: Input x coordinate.
            y: Input y coordinate.

        Returns:
            Tuple ``(x, y)`` of integer-hundred coordinates.
        """
        return PathPlanner._nearest_hundred(x), PathPlanner._nearest_hundred(y)

    @staticmethod
    def is_intersection(x: int, y: int) -> bool:
        """Return True if the point is an integer-hundred location."""
        return x % CELL_SIZE == 0 and y % CELL_SIZE == 0

    @staticmethod
    def is_on_road(x: int, y: int) -> bool:
        """Return True if the point is a valid road point inside the map.

        Every point within the map that is not a restaurant/customer
        location is a road point.
        """
        return 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE

    @staticmethod
    def snap_to_road(x: float, y: float) -> Point:
        """Bring a point inside the map so that it is a valid road point.

        Args:
            x: x coordinate.
            y: y coordinate.

        Returns:
            Point within the map bounds.
        """
        return PathPlanner.clamp(x), PathPlanner.clamp(y)

    @staticmethod
    def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
        """Return the Manhattan (street-grid) distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def is_direct_line(a: Sequence[int], b: Sequence[int]) -> bool:
        """Return True if ``b`` lies directly above/below or beside ``a``.

        This is the special case where a single straight segment connects
        both points, so no corner is required.
        """
        return a[0] == b[0] or a[1] == b[1]

    @staticmethod
    def plan(start: Sequence[int], goal: Sequence[int]) -> List[Point]:
        """Compute the waypoint list from ``start`` to ``goal``.

        The returned list excludes the start point and ends with the goal.
        An empty list means the start already equals the goal.

        Args:
            start: Current position.
            goal: Target position.

        Returns:
            Ordered list of waypoints (at most one corner).
        """
        sx, sy = int(start[0]), int(start[1])
        gx, gy = int(goal[0]), int(goal[1])
        if (sx, sy) == (gx, gy):
            return []
        # Special case: target directly above/below or beside the rider.
        if PathPlanner.is_direct_line((sx, sy), (gx, gy)):
            return [(gx, gy)]
        # General case: move horizontally first, then vertically.
        return [(gx, sy), (gx, gy)]

    @staticmethod
    def plan_route(start: Sequence[int], stops: Sequence[Sequence[int]]) -> List[Point]:
        """Plan a continuous route visiting ``stops`` in order.

        Args:
            start: Starting position.
            stops: Ordered destinations (e.g. restaurant, then customer).

        Returns:
            Concatenated waypoint list for the whole route.
        """
        points: List[Point] = []
        current = (int(start[0]), int(start[1]))
        for stop in stops:
            target = (int(stop[0]), int(stop[1]))
            points.extend(PathPlanner.plan(current, target))
            current = target
        return points

    @staticmethod
    def path_length(start: Sequence[int], waypoints: Sequence[Sequence[int]]) -> int:
        """Return the total travelled length along ``waypoints``."""
        total = 0
        current = (int(start[0]), int(start[1]))
        for point in waypoints:
            total += PathPlanner.manhattan(current, point)
            current = (int(point[0]), int(point[1]))
        return total
