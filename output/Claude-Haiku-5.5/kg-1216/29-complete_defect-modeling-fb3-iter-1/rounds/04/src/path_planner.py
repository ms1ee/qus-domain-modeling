"""Grid-based path planning for the food delivery simulator.

The map is an 800x800 unit plane divided into an 8x8 grid of 100x100 unit
cells. Streets run along the grid lines, i.e. points where the x or y
coordinate is a multiple of 100. Riders move only along axis-aligned
segments (horizontal or vertical), and the planner prefers routes whose
segments lie on streets.

Special cases handled by the planner:
    * Target directly above or below (or left/right of) the rider: a single
      straight segment is produced.
    * Multi-destination routes: ``plan_sequence`` chains legs so that a rider
      can visit several points in order with a single route object.
    * Deadlock avoidance: movement is unconditional and riders may share a
      position, so no rider ever waits on another rider.
"""

import logging
from typing import Iterable, List, Sequence, Tuple

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = 8
MIN_COORD = 0
MAX_COORD = MAP_SIZE

Point = Tuple[int, int]


def validate_coordinate(value, name: str = "coordinate") -> int:
    """Validate that ``value`` is an integer within the map range.

    Args:
        value: The value to validate.
        name: Human-readable name used in error messages.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an integer or lies outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if not MIN_COORD <= value <= MAX_COORD:
        raise ValueError(
            f"{name} must be between {MIN_COORD} and {MAX_COORD}, got {value}"
        )
    return value


def to_grid_cell(value: int) -> int:
    """Return the grid cell index (0-7) containing coordinate ``value``.

    Values at or beyond the map edge (800) are clamped into the last cell.
    """
    index = value // CELL_SIZE
    return min(max(index, 0), GRID_DIMENSION - 1)


def to_grid_center(value: int) -> int:
    """Convert a coordinate to the centre of its grid cell.

    Implements ``center = (grid_index) * 100 + 50``.
    """
    return to_grid_cell(value) * CELL_SIZE + CELL_SIZE // 2


def is_street_line(value: int) -> bool:
    """Return True if ``value`` lies on a grid line (a street)."""
    return value % CELL_SIZE == 0


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def path_length(points: Sequence[Point]) -> int:
    """Return the total Manhattan length of a polyline."""
    return sum(manhattan(p, q) for p, q in zip(points, points[1:]))


class Route:
    """A planned route made of connected axis-aligned waypoints.

    Attributes:
        waypoints: Ordered list of (x, y) points, starting at the origin.
        total_distance: Total Manhattan length of the route.
    """

    def __init__(self, waypoints: Iterable[Point], total_distance: int) -> None:
        self.waypoints: List[Point] = [tuple(p) for p in waypoints]
        self.total_distance = int(total_distance)

    def __repr__(self) -> str:
        return f"Route(waypoints={self.waypoints}, total_distance={self.total_distance})"


class PathPlanner:
    """Computes street-preferring routes on the 8x8 grid.

    Attributes:
        gridDimension: Number of grid cells per side (8).
        cellSize: Size of one grid cell in units (100).
    """

    def __init__(self, grid_dimension: int = GRID_DIMENSION, cell_size: int = CELL_SIZE) -> None:
        self.gridDimension = grid_dimension
        self.cellSize = cell_size

    def is_street_point(self, point: Point) -> bool:
        """Return True if the point lies on a street (x or y on a grid line)."""
        return is_street_line(point[0]) or is_street_line(point[1])

    def plan(self, start: Point, goal: Point) -> Route:
        """Plan an axis-aligned route from ``start`` to ``goal``.

        If the two points share an x or y coordinate, a single straight
        segment is used (the "directly above/below" special case). Otherwise
        two candidate L-shaped routes are scored by how many of their
        segments lie on streets, and the better one is returned.

        Args:
            start: Starting point (x, y).
            goal: Destination point (x, y).

        Returns:
            A Route whose first waypoint is ``start`` and last is ``goal``.
        """
        sx, sy = start
        gx, gy = goal
        if sx == gx or sy == gy:
            waypoints = [tuple(start), tuple(goal)]
        else:
            # Option A: horizontal along y=sy, then vertical along x=gx.
            score_a = int(is_street_line(sy)) + int(is_street_line(gx))
            # Option B: vertical along x=sx, then horizontal along y=gy.
            score_b = int(is_street_line(gy)) + int(is_street_line(sx))
            corner = (gx, sy) if score_a >= score_b else (sx, gy)
            waypoints = [tuple(start), corner, tuple(goal)]
        route = Route(waypoints, path_length(waypoints))
        logger.debug("Planned route %s -> %s: %s", start, goal, route.waypoints)
        return route

    def plan_sequence(self, start: Point, goals: Sequence[Point]) -> Route:
        """Plan a continuous route that visits ``goals`` in order.

        Args:
            start: Starting point.
            goals: Ordered destinations.

        Returns:
            A single Route covering every leg.
        """
        points: List[Point] = [tuple(start)]
        current = tuple(start)
        for goal in goals:
            leg = self.plan(current, goal)
            points.extend(leg.waypoints[1:])
            current = tuple(goal)
        return Route(points, path_length(points))
