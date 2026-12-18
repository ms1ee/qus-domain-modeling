"""Grid-based path planning for the food delivery simulator.

The map is an 800x800 coordinate system divided into an 8x8 grid of 100x100
cells. Streets lie on the grid lines (points whose x or y coordinate is a
multiple of 100). Cell centers are located at ``100 * k + 50``.

Routes are axis-aligned polylines. A rider first moves onto the nearest street,
travels along streets (choosing the corner that keeps the most segments on
streets), and finally reaches the target cell center. When the start and goal
share an x or y coordinate (rider directly above or below the target), a
straight-line route is used as a special case.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import List, Sequence, Tuple

logger = logging.getLogger("dispatch.path_planner")

GRID_SIZE = 8
CELL_SIZE = 100
MAP_SIZE = GRID_SIZE * CELL_SIZE  # 800
HALF_CELL = CELL_SIZE // 2  # 50
DEFAULT_SPEED = 50

Point = Tuple[int, int]


def cell_center(coord: int) -> int:
    """Convert an input coordinate into the center of its grid cell.

    Formula: ``center = (coord // 100) * 100 + 50``. Values are clamped to the
    valid map range first so that 800 maps to the last cell (center 750).

    Args:
        coord: Integer coordinate in the range 0-800.

    Returns:
        The center coordinate of the containing cell.

    Raises:
        ValueError: If ``coord`` cannot be converted to an integer.
    """
    try:
        value = int(coord)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Coordinate {coord!r} is not an integer") from exc
    clamped = min(max(value, 0), MAP_SIZE - 1)
    return (clamped // CELL_SIZE) * CELL_SIZE + HALF_CELL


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
    """Return True if the point lies on a street (grid line).

    Args:
        point: ``(x, y)`` coordinates.

    Returns:
        True when x or y is a multiple of the cell size.
    """
    return point[0] % CELL_SIZE == 0 or point[1] % CELL_SIZE == 0


def _is_street_segment(a: Point, b: Point) -> bool:
    """Return True if an axis-aligned segment runs along a street line."""
    if a[0] == b[0]:
        return a[0] % CELL_SIZE == 0
    if a[1] == b[1]:
        return a[1] % CELL_SIZE == 0
    return False


def _nearest_street_coord(value: int) -> int:
    """Round a single coordinate to the nearest grid line within the map."""
    snapped = ((value + HALF_CELL) // CELL_SIZE) * CELL_SIZE
    return min(max(snapped, 0), MAP_SIZE)


@dataclass
class Route:
    """A planned route.

    Attributes:
        waypoints: Ordered points to visit, excluding the start position.
        total_distance: Total Manhattan length of the route.
        estimated_ticks: Ticks needed at the planned speed.
        special_case: True when the straight-line special case was used.
    """

    waypoints: List[Point] = field(default_factory=list)
    total_distance: float = 0.0
    estimated_ticks: int = 0
    special_case: bool = False


@dataclass
class GridCell:
    """A single cell of the 8x8 grid.

    Attributes:
        grid_x: Column index (0-7).
        grid_y: Row index (0-7).
        center_x: Center x coordinate.
        center_y: Center y coordinate.
        is_street: True when the cell is bounded by streets.
    """

    grid_x: int
    grid_y: int
    center_x: int
    center_y: int
    is_street: bool


class Grid:
    """The 8x8 grid representation of the map."""

    def __init__(self, width: int = GRID_SIZE, height: int = GRID_SIZE,
                 map_size: int = MAP_SIZE) -> None:
        """Build all grid cells.

        Args:
            width: Number of columns.
            height: Number of rows.
            map_size: Size of the coordinate system (800).
        """
        self.width = width
        self.height = height
        self.map_size = map_size
        self.cell_size = map_size // width
        self.cells: List[GridCell] = [
            GridCell(gx, gy, gx * self.cell_size + self.cell_size // 2,
                     gy * self.cell_size + self.cell_size // 2, True)
            for gy in range(height)
            for gx in range(width)
        ]

    def cell_at(self, x: int, y: int) -> GridCell:
        """Return the cell containing the coordinate ``(x, y)``.

        Args:
            x: x coordinate (clamped to the map).
            y: y coordinate (clamped to the map).

        Returns:
            The matching GridCell.
        """
        gx = min(max(x, 0), self.map_size - 1) // self.cell_size
        gy = min(max(y, 0), self.map_size - 1) // self.cell_size
        return self.cells[gy * self.width + gx]


class PathPlanner:
    """Computes street-first routes between two points on the grid."""

    def __init__(self, grid_size: int = GRID_SIZE, cell_size: int = CELL_SIZE) -> None:
        """Create a planner.

        Args:
            grid_size: Number of cells per side.
            cell_size: Size of each cell in map units.
        """
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.grid = Grid(grid_size, grid_size, grid_size * cell_size)

    def snap_to_street(self, point: Point) -> Point:
        """Move a point onto the nearest street with a single-axis step.

        The axis with the smaller distance to a grid line is snapped. Ties are
        resolved in favour of the x axis.

        Args:
            point: Point to snap.

        Returns:
            The point itself if already on a street, otherwise the snapped point.
        """
        if is_street_point(point):
            return point
        x, y = point
        dx = min(x % self.cell_size, self.cell_size - x % self.cell_size)
        dy = min(y % self.cell_size, self.cell_size - y % self.cell_size)
        if dx <= dy:
            return (_nearest_street_coord(x), y)
        return (x, _nearest_street_coord(y))

    def plan(self, start: Point, goal: Point, speed: int = DEFAULT_SPEED) -> Route:
        """Plan a route from ``start`` to ``goal``.

        Args:
            start: Current position of the rider.
            goal: Target cell center.
            speed: Movement speed in units per tick.

        Returns:
            A Route whose waypoints are axis-aligned and exclude ``start``.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return Route([], 0.0, 0, False)

        special = start[0] == goal[0] or start[1] == goal[1]
        if special:
            # Special case: rider directly above/below/left/right of target.
            raw: List[Point] = [goal]
        else:
            s = self.snap_to_street(start)
            g = self.snap_to_street(goal)
            c1 = (g[0], s[1])  # horizontal first
            c2 = (s[0], g[1])  # vertical first

            def score(corner: Point) -> int:
                return int(_is_street_segment(s, corner)) + int(_is_street_segment(corner, g))

            corner = c1 if score(c1) >= score(c2) else c2
            raw = [s, corner, g, goal]

        waypoints: List[Point] = []
        prev = start
        for point in raw:
            if point != prev:
                waypoints.append(point)
                prev = point

        total = 0
        last = start
        for point in waypoints:
            total += manhattan(last, point)
            last = point
        ticks = math.ceil(total / speed) if speed > 0 else 0
        logger.debug("Planned route %s -> %s: %s", start, goal, waypoints)
        return Route(waypoints, float(total), ticks, special)

    @staticmethod
    def polyline(points: Sequence[Point]) -> List[Point]:
        """Return a list copy of a sequence of points (helper for display)."""
        return [(int(p[0]), int(p[1])) for p in points]
