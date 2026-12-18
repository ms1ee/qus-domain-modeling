"""Grid-based path planning for the food delivery simulator.

The map is an 800x800 coordinate system split into an 8x8 grid of 100x100
cells. Streets are the grid lines where ``x`` or ``y`` is a multiple of 100.
Routes prefer street segments and use right-angle turns. Cell centers are
the pickup and drop-off points.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import List, Sequence, Tuple

from config import CELL_SIZE, DEFAULT_RIDER_SPEED, GRID_SIZE, MAP_SIZE

logger = logging.getLogger(__name__)

Point = Tuple[int, int]
CELL_CENTER_OFFSET = CELL_SIZE // 2


def is_valid_coordinate(value: object) -> bool:
    """Return True if ``value`` is an integer (not bool) within 0-800."""
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= MAP_SIZE


def is_street_point(x: int, y: int) -> bool:
    """Return True if the point lies on a street grid line."""
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def grid_index(value: int) -> int:
    """Map a coordinate to its grid index, clamped to the valid range."""
    return min(max(value // CELL_SIZE, 0), GRID_SIZE - 1)


def grid_center(value: int) -> int:
    """Convert a coordinate to the center of its grid cell.

    Implements ``center = (value // 100) * 100 + 50``, with the index
    clamped so that the boundary value 800 maps to the last cell.
    """
    return grid_index(value) * CELL_SIZE + CELL_CENTER_OFFSET


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _segment_on_street(p: Point, q: Point) -> bool:
    """Return True if an axis-aligned segment lies on a street line."""
    if p == q:
        return True
    if p[1] == q[1]:
        return p[1] % CELL_SIZE == 0
    if p[0] == q[0]:
        return p[0] % CELL_SIZE == 0
    return False


def _nearest_line(value: int) -> int:
    """Return the nearest street line coordinate to ``value``."""
    line = (value + CELL_SIZE // 2) // CELL_SIZE * CELL_SIZE
    return min(max(line, 0), MAP_SIZE)


@dataclass
class GridCell:
    """A single 100x100 cell of the map.

    Attributes:
        grid_x: Column index (0-7).
        grid_y: Row index (0-7).
        center_x: X coordinate of the cell center.
        center_y: Y coordinate of the cell center.
        is_street: Whether the cell center itself lies on a street.
    """

    grid_x: int
    grid_y: int
    center_x: int
    center_y: int
    is_street: bool = False


class GridMap:
    """The 8x8 grid representation of the 800x800 map."""

    def __init__(self, width: int = GRID_SIZE, height: int = GRID_SIZE,
                 map_size: int = MAP_SIZE) -> None:
        """Create all grid cells.

        Args:
            width: Number of columns.
            height: Number of rows.
            map_size: Side length of the coordinate system.
        """
        self.width = width
        self.height = height
        self.map_size = map_size
        self.cells: List[GridCell] = [
            GridCell(gx, gy, gx * CELL_SIZE + CELL_CENTER_OFFSET,
                     gy * CELL_SIZE + CELL_CENTER_OFFSET)
            for gy in range(height)
            for gx in range(width)
        ]

    def cell_at(self, x: int, y: int) -> GridCell:
        """Return the cell containing the coordinate ``(x, y)``."""
        return self.cells[grid_index(y) * self.width + grid_index(x)]


@dataclass
class Route:
    """A planned route.

    Attributes:
        waypoints: Ordered points to visit, excluding the start point.
        total_distance: Total Manhattan length of the route.
        estimated_ticks: Number of ticks needed at the planned speed.
    """

    waypoints: List[Point] = field(default_factory=list)
    total_distance: float = 0.0
    estimated_ticks: int = 0


class PathPlanner:
    """Plans street-priority, right-angle routes on the grid."""

    def __init__(self, grid_size: int = GRID_SIZE, cell_size: int = CELL_SIZE) -> None:
        """Create a planner for the given grid geometry.

        Args:
            grid_size: Number of cells per row/column.
            cell_size: Side length of each cell in map units.
        """
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.grid_map = GridMap()

    @staticmethod
    def _check_point(point: Point) -> None:
        """Raise ValueError if the point has coordinates outside 0-800."""
        if len(point) != 2 or not all(is_valid_coordinate(v) for v in point):
            raise ValueError(f"Invalid point {point!r}; coordinates must be integers 0-{MAP_SIZE}.")

    def nearest_street_point(self, point: Point) -> Point:
        """Return the closest point on a street to ``point``.

        If the point is already on a street it is returned unchanged.
        """
        x, y = point
        if is_street_point(x, y):
            return (x, y)
        candidates = [(_nearest_line(x), y), (x, _nearest_line(y))]
        return min(candidates, key=lambda p: manhattan(p, point))

    def adjacent_street_points(self, goal: Point) -> List[Point]:
        """Return street points adjacent to a cell center ``goal``."""
        gx, gy = goal
        h = CELL_CENTER_OFFSET
        candidates = [(gx - h, gy), (gx + h, gy), (gx, gy - h), (gx, gy + h)]
        valid = [p for p in candidates
                 if 0 <= p[0] <= MAP_SIZE and 0 <= p[1] <= MAP_SIZE and is_street_point(*p)]
        return valid or [self.nearest_street_point(goal)]

    @staticmethod
    def _street_route(a: Point, b: Point) -> List[Point]:
        """Build a right-angle route between two street points, street-first.

        Tries a single-corner route first, then two detours via the nearest
        street lines. Returns a list that starts with ``a`` and ends with ``b``.
        """
        ax, ay = a
        bx, by = b
        corner_a = (bx, ay)
        corner_b = (ax, by)
        for corner in (corner_a, corner_b):
            if _segment_on_street(a, corner) and _segment_on_street(corner, b):
                return [a, corner, b]
        ys = _nearest_line(ay)
        xs = _nearest_line(ax)
        detours = [
            [a, (ax, ys), (bx, ys), b],
            [a, (xs, ay), (xs, by), b],
        ]
        for route in detours:
            if all(_segment_on_street(route[i], route[i + 1]) for i in range(len(route) - 1)):
                return route
        logger.debug("No fully street-based route between %s and %s", a, b)
        return [a, corner_a, b]

    def plan(self, start: Point, goal: Point, speed: int = DEFAULT_RIDER_SPEED) -> Route:
        """Plan a route from ``start`` to ``goal``.

        The route first moves from the start to the nearest street, follows
        streets to the street point nearest the goal, then makes the final
        approach to the goal cell center. Special case: if start and goal
        are identical the route is empty.

        Args:
            start: Starting coordinates.
            goal: Destination coordinates (usually a cell center).
            speed: Units per tick, used to estimate travel time.

        Returns:
            A Route whose waypoints exclude ``start`` and end at ``goal``.

        Raises:
            ValueError: If coordinates are invalid or speed is not positive.
        """
        self._check_point(start)
        self._check_point(goal)
        if speed <= 0:
            raise ValueError("Speed must be a positive integer.")
        if start == goal:
            return Route(waypoints=[], total_distance=0.0, estimated_ticks=0)

        entry = self.nearest_street_point(start)
        if is_street_point(*goal):
            approach = goal
        else:
            approach = min(self.adjacent_street_points(goal), key=lambda p: manhattan(entry, p))

        raw: List[Point] = [start]
        if entry != start:
            raw.append(entry)
        raw.extend(self._street_route(entry, approach))
        if approach != goal:
            raw.append(goal)

        path: List[Point] = []
        for point in raw:
            if not path or path[-1] != point:
                path.append(point)

        distance = float(sum(manhattan(path[i], path[i + 1]) for i in range(len(path) - 1)))
        ticks = math.ceil(distance / speed)
        return Route(waypoints=path[1:], total_distance=distance, estimated_ticks=ticks)

    def plan_multi(self, points: Sequence[Point], speed: int = DEFAULT_RIDER_SPEED) -> Route:
        """Plan a continuous route visiting several points in order.

        Used for the rider-to-restaurant-to-customer trip. Each leg is
        planned with :meth:`plan` and the legs are concatenated.

        Args:
            points: Sequence of at least one point; the first is the start.
            speed: Units per tick.

        Returns:
            A Route covering all legs.
        """
        if not points:
            raise ValueError("At least one point is required.")
        waypoints: List[Point] = []
        total = 0.0
        current = points[0]
        for nxt in points[1:]:
            leg = self.plan(current, nxt, speed)
            waypoints.extend(leg.waypoints)
            total += leg.total_distance
            current = nxt
        return Route(waypoints=waypoints, total_distance=total,
                     estimated_ticks=math.ceil(total / speed) if total else 0)
