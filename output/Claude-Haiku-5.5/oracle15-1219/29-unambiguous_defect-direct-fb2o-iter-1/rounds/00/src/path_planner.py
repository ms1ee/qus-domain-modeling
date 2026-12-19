"""Grid-based path planning on the 8x8 street network.

The map is an 800x800 coordinate system divided into 8x8 cells of 100x100
units. Streets are the grid lines where ``x`` or ``y`` is a multiple of 100.
Restaurant and customer locations are the street intersections (both
coordinates multiples of 100). Riders always stay on streets and move in
axis-aligned straight lines, turning only at intersections.
"""

from typing import List, Sequence, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = 8


class PathPlanner:
    """Stateless helper providing street-following path computations."""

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
    def _nearest_street_line(value: float) -> int:
        """Snap one coordinate to the nearest grid line (ties go upward)."""
        value = PathPlanner.clamp(value)
        snapped = ((value + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE
        return min(MAP_SIZE, snapped)

    @staticmethod
    def to_grid_point(x: float, y: float) -> Point:
        """Convert input coordinates to the nearest street intersection.

        Input coordinates in the 0-800 range are adjusted so that both
        components are integer hundreds. Values outside the range are
        clamped to the map boundary first.

        Args:
            x: Input x coordinate.
            y: Input y coordinate.

        Returns:
            Tuple ``(x, y)`` of grid-aligned integer coordinates.
        """
        return PathPlanner._nearest_street_line(x), PathPlanner._nearest_street_line(y)

    @staticmethod
    def is_intersection(x: int, y: int) -> bool:
        """Return True if the point is a street intersection."""
        return x % CELL_SIZE == 0 and y % CELL_SIZE == 0

    @staticmethod
    def is_on_road(x: int, y: int) -> bool:
        """Return True if the point lies on the street network."""
        if not (0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE):
            return False
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def snap_to_road(x: float, y: float) -> Point:
        """Move a point onto the nearest street.

        Args:
            x: x coordinate.
            y: y coordinate.

        Returns:
            Point lying on a street within the map bounds.
        """
        x = PathPlanner.clamp(x)
        y = PathPlanner.clamp(y)
        if PathPlanner.is_on_road(x, y):
            return x, y
        dist_x = min(x % CELL_SIZE, CELL_SIZE - x % CELL_SIZE)
        dist_y = min(y % CELL_SIZE, CELL_SIZE - y % CELL_SIZE)
        if dist_x <= dist_y:
            return PathPlanner._nearest_street_line(x), y
        return x, PathPlanner._nearest_street_line(y)

    @staticmethod
    def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def is_direct_line(a: Sequence[int], b: Sequence[int]) -> bool:
        """Return True if ``b`` is directly above/below or left/right of ``a``.

        This is the special case where a single straight street segment
        connects both points, so no corner is required.
        """
        return a[0] == b[0] or a[1] == b[1]

    @staticmethod
    def _l_shape(a: Point, b: Point) -> List[Point]:
        """Return waypoints from intersection ``a`` to ``b`` along streets.

        Movement is horizontal first, then vertical. Straight-line cases
        (special case: same row or column) need only the destination.
        """
        if a == b:
            return []
        if PathPlanner.is_direct_line(a, b):
            return [b]
        return [(b[0], a[1]), b]

    @staticmethod
    def plan(start: Sequence[int], goal: Sequence[int]) -> List[Point]:
        """Compute the waypoint list from ``start`` to ``goal`` along streets.

        The returned list excludes the start point and ends with the goal.
        An empty list means the start already equals the goal.

        Args:
            start: Current position (must be on a street).
            goal: Target position (an intersection).

        Returns:
            Ordered list of waypoints.
        """
        sx, sy = int(start[0]), int(start[1])
        gx, gy = int(goal[0]), int(goal[1])
        if (sx, sy) == (gx, gy):
            return []
        # Special case: the goal is directly above/below/left/right, so the
        # rider can follow the single street that contains both points.
        if sx == gx or sy == gy:
            return [(gx, gy)]
        if PathPlanner.is_intersection(sx, sy):
            return PathPlanner._l_shape((sx, sy), (gx, gy))
        # Start is mid-block: first reach one of the two segment endpoints.
        if sx % CELL_SIZE == 0:
            low = (sy // CELL_SIZE) * CELL_SIZE
            high = low + CELL_SIZE
            candidates = [(sx, low), (sx, high)]
        else:
            low = (sx // CELL_SIZE) * CELL_SIZE
            high = low + CELL_SIZE
            candidates = [(low, sy), (high, sy)]
        entry = min(candidates, key=lambda p: PathPlanner.manhattan(p, (gx, gy)))
        return [entry] + PathPlanner._l_shape(entry, (gx, gy))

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
