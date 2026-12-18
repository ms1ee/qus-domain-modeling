"""Grid-based path planning on the 800x800 street map.

The map is divided into 8x8 cells of 100x100 units. Grid lines (points whose
x or y coordinate is a multiple of 100) are streets; points where both
coordinates are multiples of 100 are intersections and serve as restaurant /
customer locations. Riders always move along streets with horizontal or
vertical unit steps and may make right-angle turns at intersections.
"""

from typing import List, Tuple

GRID_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = GRID_SIZE // CELL_SIZE

Point = Tuple[int, int]

_MAX_ROUTE_STEPS = 10000


class PathPlanner:
    """Pathfinding helper for riders moving on the street grid.

    Attributes:
        grid_size: Map side length in units (800 by default).
    """

    def __init__(self, gridSize: int = GRID_SIZE) -> None:
        """Create a planner for a square map of side ``gridSize``.

        Args:
            gridSize: Side length of the map in units.
        """
        self.grid_size = int(gridSize)

    @staticmethod
    def in_bounds(x: int, y: int) -> bool:
        """Return True when the point lies inside the map.

        Args:
            x: Horizontal coordinate.
            y: Vertical coordinate.
        """
        return 0 <= x <= GRID_SIZE and 0 <= y <= GRID_SIZE

    @staticmethod
    def is_road(x: int, y: int) -> bool:
        """Return True when the point lies on a street (grid line).

        Args:
            x: Horizontal coordinate.
            y: Vertical coordinate.
        """
        return (PathPlanner.in_bounds(x, y)
                and (x % CELL_SIZE == 0 or y % CELL_SIZE == 0))

    @staticmethod
    def is_location(x: int, y: int) -> bool:
        """Return True when the point is a restaurant/customer location.

        Args:
            x: Horizontal coordinate.
            y: Vertical coordinate.
        """
        return (PathPlanner.in_bounds(x, y)
                and x % CELL_SIZE == 0 and y % CELL_SIZE == 0)

    @staticmethod
    def snap(value: int) -> int:
        """Clamp a coordinate to 0-800 and snap it to the nearest 100.

        Args:
            value: Raw coordinate supplied by the user.

        Returns:
            The adjusted coordinate, a multiple of 100 within the map.
        """
        clamped = min(max(int(value), 0), GRID_SIZE)
        return min(GRID_SIZE, (clamped + CELL_SIZE // 2) // CELL_SIZE * CELL_SIZE)

    @staticmethod
    def snap_point(x: int, y: int) -> Point:
        """Snap both coordinates of a point to the nearest location.

        Args:
            x: Raw horizontal coordinate.
            y: Raw vertical coordinate.

        Returns:
            Tuple ``(x, y)`` of grid-aligned coordinates.
        """
        return PathPlanner.snap(x), PathPlanner.snap(y)

    @staticmethod
    def all_intersections() -> List[Point]:
        """Return all 81 intersection points of the 8x8 grid."""
        return [(x, y)
                for x in range(0, GRID_SIZE + 1, CELL_SIZE)
                for y in range(0, GRID_SIZE + 1, CELL_SIZE)]

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points.

        Args:
            a: First point.
            b: Second point.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def next_steps(x: int, y: int, tx: int, ty: int) -> List[Point]:
        """Return the street-valid unit steps that reduce the distance to target.

        Steps are ordered by preference: the axis with the larger remaining
        distance is listed first. When the target is directly above or below
        (or left or right of) the current point only the single valid axis
        is returned, which implements the special straight-line case.

        Args:
            x: Current horizontal coordinate.
            y: Current vertical coordinate.
            tx: Target horizontal coordinate.
            ty: Target vertical coordinate.

        Returns:
            List of candidate next points (empty when already at target).
        """
        dx = tx - x
        dy = ty - y
        if dx == 0 and dy == 0:
            return []
        horizontal: List[Point] = []
        vertical: List[Point] = []
        if dx != 0:
            horizontal.append((x + (1 if dx > 0 else -1), y))
        if dy != 0:
            vertical.append((x, y + (1 if dy > 0 else -1)))
        ordered = horizontal + vertical if abs(dx) >= abs(dy) else vertical + horizontal
        return [p for p in ordered if PathPlanner.is_road(p[0], p[1])]

    @staticmethod
    def plan_route(start: Point, goal: Point) -> List[Point]:
        """Compute a unit-step street route from ``start`` to ``goal``.

        Args:
            start: Starting point, must lie on a street.
            goal: Destination point, must lie on a street.

        Returns:
            List of points beginning with ``start`` and ending with ``goal``.

        Raises:
            ValueError: If either point is not on a street.
            RuntimeError: If no route can be produced.
        """
        if not PathPlanner.is_road(*start) or not PathPlanner.is_road(*goal):
            raise ValueError("Route endpoints must lie on the street grid.")
        path: List[Point] = [start]
        current = start
        while current != goal:
            candidates = PathPlanner.next_steps(current[0], current[1],
                                                goal[0], goal[1])
            if not candidates:
                raise RuntimeError("No street route found.")
            current = candidates[0]
            path.append(current)
            if len(path) > _MAX_ROUTE_STEPS:
                raise RuntimeError("Route exceeded maximum length.")
        return path
