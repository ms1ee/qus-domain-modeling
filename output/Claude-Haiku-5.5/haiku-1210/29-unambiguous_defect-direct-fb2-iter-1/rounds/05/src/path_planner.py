"""Grid-based path planning for the 8x8 food delivery map.

The map is an 800x800 coordinate system divided into 8x8 cells of 100x100
units. Streets are the grid lines where ``x % 100 == 0`` or ``y % 100 == 0``.
Restaurant and customer locations are cell centers (``x % 100 == 50`` and
``y % 100 == 50``). Routes travel along streets, using right-angle turns, and
enter or leave a block through one of its corners.
"""

from typing import Iterable, List, Tuple

Point = Tuple[int, int]

GRID_SIZE = 8
CELL_SIZE = 100
CELL_HALF = CELL_SIZE // 2
MAP_MAX = GRID_SIZE * CELL_SIZE
DISPLAY_STEP = CELL_HALF


def clamp_coordinate(value: int) -> int:
    """Clamp a raw coordinate into the valid map range ``0..800``.

    Args:
        value: Raw coordinate value.

    Returns:
        The clamped integer coordinate.
    """
    return max(0, min(MAP_MAX, int(value)))


def to_cell_center(value: int) -> int:
    """Convert a raw 0-800 coordinate to the center of its grid cell.

    Uses ``center = (value // 100) * 100 + 50``; the value 800 belongs to
    the last cell.

    Args:
        value: Raw coordinate value.

    Returns:
        Center coordinate of the containing cell.
    """
    value = clamp_coordinate(value)
    cell = min(value // CELL_SIZE, GRID_SIZE - 1)
    return cell * CELL_SIZE + CELL_HALF


def to_grid_point(x: int, y: int) -> Point:
    """Convert raw coordinates into a grid cell center point.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        ``(center_x, center_y)`` tuple.
    """
    return (to_cell_center(x), to_cell_center(y))


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.

    Returns:
        ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def is_street_point(point: Point) -> bool:
    """Return True if the point lies on a street grid line.

    Args:
        point: Point to test.

    Returns:
        True when x or y is a multiple of 100.
    """
    return point[0] % CELL_SIZE == 0 or point[1] % CELL_SIZE == 0


def is_intersection(point: Point) -> bool:
    """Return True if the point is a street intersection (both coords % 100 == 0).

    Args:
        point: Point to test.

    Returns:
        True for intersections.
    """
    return point[0] % CELL_SIZE == 0 and point[1] % CELL_SIZE == 0


def is_cell_center(point: Point) -> bool:
    """Return True if the point is a restaurant/customer cell center.

    Args:
        point: Point to test.

    Returns:
        True when both coordinates are cell centers.
    """
    return point[0] % CELL_SIZE == CELL_HALF and point[1] % CELL_SIZE == CELL_HALF


def cell_corners(center: Point) -> List[Point]:
    """Return the four street corners surrounding a cell center.

    Args:
        center: Cell center point.

    Returns:
        List of corner intersections of the cell.
    """
    ox = center[0] - CELL_HALF
    oy = center[1] - CELL_HALF
    return [
        (ox, oy),
        (ox + CELL_SIZE, oy),
        (ox, oy + CELL_SIZE),
        (ox + CELL_SIZE, oy + CELL_SIZE),
    ]


def _street_intersections(point: Point) -> List[Point]:
    """Return the two intersections bounding a non-intersection street point.

    Args:
        point: A road point on a street line but not an intersection.

    Returns:
        List of the two neighbouring intersections along that street.
    """
    x, y = point
    if x % CELL_SIZE == 0:
        low = (y // CELL_SIZE) * CELL_SIZE
        return [(x, low), (x, min(low + CELL_SIZE, MAP_MAX))]
    low = (x // CELL_SIZE) * CELL_SIZE
    return [(low, y), (min(low + CELL_SIZE, MAP_MAX), y)]


class PathPlanner:
    """Plans unit-step routes on the street grid.

    Routes are lists of integer points, one unit per tick step, excluding
    the start point and ending at the goal. Routes prefer streets; the only
    off-street movement happens inside the first/last block to reach a cell
    center or to join a street (the "last mile" special case).
    """

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Compute the list of unit-step points from ``start`` to ``goal``.

        Args:
            start: Current position.
            goal: Destination position (street intersection or cell center).

        Returns:
            Ordered list of points to visit, ending at ``goal``. Empty when
            ``start == goal``.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        points: List[Point] = []
        current = start
        if is_cell_center(current):
            exit_corner = min(cell_corners(current), key=lambda c: manhattan(c, goal))
            points.extend(self._manhattan_steps(current, exit_corner))
            current = exit_corner
        else:
            if not is_street_point(current):
                # Off-street point: step sideways to the nearest street line.
                street_x = max(0, min(MAP_MAX, round(current[0] / CELL_SIZE) * CELL_SIZE))
                target = (street_x, current[1])
                points.extend(self._manhattan_steps(current, target))
                current = target
            if not is_intersection(current):
                # Walk along the street to the nearer intersection first.
                nearest = min(_street_intersections(current),
                              key=lambda c: manhattan(c, goal))
                points.extend(self._manhattan_steps(current, nearest))
                current = nearest
        if is_cell_center(goal):
            entry = min(cell_corners(goal), key=lambda c: manhattan(c, current))
            points.extend(self._street_route(current, entry))
            points.extend(self._manhattan_steps(entry, goal))
        else:
            points.extend(self._street_route(current, goal))
        return points

    def route_length(self, start: Point, goal: Point) -> int:
        """Return the number of unit steps of the planned route.

        Args:
            start: Start point.
            goal: Goal point.

        Returns:
            Route length in grid units.
        """
        return len(self.plan(start, goal))

    @staticmethod
    def is_special_route(points: Iterable[Point]) -> bool:
        """Return True if any point of the route leaves the streets.

        Args:
            points: Route points.

        Returns:
            True when the route contains a block-interior (special) segment.
        """
        return any(not is_street_point(p) for p in points)

    @staticmethod
    def _manhattan_steps(a: Point, b: Point) -> List[Point]:
        """Generate unit steps first along x, then along y, from a to b.

        Args:
            a: Start point (excluded from output).
            b: End point (included in output).

        Returns:
            List of intermediate and final points.
        """
        points: List[Point] = []
        x, y = a
        step = 1 if b[0] >= x else -1
        while x != b[0]:
            x += step
            points.append((x, y))
        step = 1 if b[1] >= y else -1
        while y != b[1]:
            y += step
            points.append((x, y))
        return points

    def _street_route(self, a: Point, b: Point) -> List[Point]:
        """Route between two street intersections along the grid streets.

        Moves horizontally along the street at ``a.y`` to ``b.x`` and then
        vertically along the street at ``b.x`` to ``b.y``. Non-intersection
        endpoints fall back to a direct Manhattan walk.

        Args:
            a: Start intersection.
            b: Goal intersection.

        Returns:
            List of unit-step points, ending at ``b``.
        """
        if not (is_intersection(a) and is_intersection(b)):
            return self._manhattan_steps(a, b)
        points: List[Point] = []
        x, y = a
        step = 1 if b[0] >= x else -1
        while x != b[0]:
            x += step
            points.append((x, y))
        step = 1 if b[1] >= y else -1
        while y != b[1]:
            y += step
            points.append((x, y))
        return points
