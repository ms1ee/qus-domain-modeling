"""Grid-based path planning for the food delivery simulator.

The city is an 800x800 unit map divided into an 8x8 grid of 100x100 unit
cells.  Streets run through the centre line of every cell (x = 50 + 100k and
y = 50 + 100k), so every planned route is built from axis-aligned segments
that travel along streets.  Special cases such as a target located directly
above or below the rider are handled by straight-line movement.
"""

from __future__ import annotations

import logging
import math
from typing import List, Tuple

Point = Tuple[int, int]
Cell = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
CELL_CENTER_OFFSET = CELL_SIZE // 2
ROUTE_SAMPLE_STEP = 10

logger = logging.getLogger(__name__)


def validate_coord(value: object) -> int:
    """Validate a single map coordinate.

    Args:
        value: Candidate coordinate.

    Returns:
        The validated integer coordinate.

    Raises:
        TypeError: If the value is not an integer (booleans are rejected).
        ValueError: If the value lies outside the 0-800 range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"coordinate {value} is outside the range 0-{MAP_SIZE}")
    return value


def grid_index(value: int) -> int:
    """Return the grid index (0-7) containing a map coordinate.

    The coordinate ``MAP_SIZE`` (800) is a boundary value and is mapped to
    the last cell so that it stays inside the 8x8 grid.

    Args:
        value: Map coordinate in the range 0-800.

    Returns:
        Grid index in the range 0-7.
    """
    validate_coord(value)
    return min(value // CELL_SIZE, GRID_SIZE - 1)


def to_cell_center(x: int, y: int) -> Point:
    """Convert raw map coordinates into the centre point of their grid cell.

    Implements ``center_x = (grid_x // 100) * 100 + 50``.

    Args:
        x: Map x coordinate (0-800).
        y: Map y coordinate (0-800).

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    gx = grid_index(x)
    gy = grid_index(y)
    return (gx * CELL_SIZE + CELL_CENTER_OFFSET,
            gy * CELL_SIZE + CELL_CENTER_OFFSET)


def point_to_cell(point: Point) -> Cell:
    """Return the grid cell ``(gx, gy)`` containing a map point.

    Args:
        point: Map point ``(x, y)``.

    Returns:
        Tuple of grid indices.
    """
    return (grid_index(point[0]), grid_index(point[1]))


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.

    Returns:
        Sum of absolute differences of the coordinates.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _sign(value: int) -> int:
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


def _segment_samples(a: Point, b: Point) -> List[Point]:
    """Sample points along an axis-aligned path from ``a`` to ``b``.

    The path moves horizontally first and then vertically.  Samples are
    taken every ``ROUTE_SAMPLE_STEP`` units so that every cell crossed by the
    route is reported.
    """
    samples: List[Point] = [a]
    dx = b[0] - a[0]
    dy = b[1] - a[1]
    sx = _sign(dx)
    travelled = 0
    while travelled < abs(dx):
        travelled = min(abs(dx), travelled + ROUTE_SAMPLE_STEP)
        samples.append((a[0] + sx * travelled, a[1]))
    sy = _sign(dy)
    travelled = 0
    while travelled < abs(dy):
        travelled = min(abs(dy), travelled + ROUTE_SAMPLE_STEP)
        samples.append((b[0], a[1] + sy * travelled))
    return samples


class PathPlanner:
    """Plans and advances movement along street-aligned grid routes."""

    def plan(self, start: Point, goal: Point,
             prefer_vertical: bool = False) -> List[Point]:
        """Plan an axis-aligned route from ``start`` to ``goal``.

        When start and goal share an x or y coordinate (the target is
        directly above, below, left or right), a straight line is returned.
        Otherwise a single right-angle turn is used.  The default turn keeps
        the rider on its current street first (horizontal first); passing
        ``prefer_vertical=True`` yields the alternative turn, which is used
        to route around congested points.

        Args:
            start: Current position of the rider.
            goal: Destination point.
            prefer_vertical: Choose the vertical-first corner when True.

        Returns:
            List of waypoints ending at ``goal``.  Empty when already there.
        """
        if start == goal:
            return []
        if start[0] == goal[0] or start[1] == goal[1]:
            return [goal]
        if prefer_vertical:
            corner = (start[0], goal[1])
        else:
            corner = (goal[0], start[1])
        return [corner, goal]

    def plan_route(self, start: Point, stops: List[Point]) -> List[Point]:
        """Plan a continuous route through several stops in order.

        Args:
            start: Starting position.
            stops: Ordered destinations, e.g. restaurant then customer.

        Returns:
            Concatenated list of waypoints.
        """
        waypoints: List[Point] = []
        current = start
        for stop in stops:
            waypoints.extend(self.plan(current, stop))
            current = stop
        return waypoints

    def advance(self, current: Point, waypoints: List[Point],
                speed: int) -> Tuple[Point, List[Point]]:
        """Move up to ``speed`` units along a list of waypoints.

        Args:
            current: Current position.
            waypoints: Remaining waypoints to follow in order.
            speed: Maximum Manhattan distance to travel this tick.

        Returns:
            Tuple ``(new_position, remaining_waypoints)``.
        """
        pos: Point = (current[0], current[1])
        route = list(waypoints)
        budget = int(speed)
        while budget > 0 and route:
            target = route[0]
            dx = target[0] - pos[0]
            dy = target[1] - pos[1]
            distance = abs(dx) + abs(dy)
            if distance <= budget:
                pos = (target[0], target[1])
                budget -= distance
                route.pop(0)
                continue
            if dx:
                step = min(abs(dx), budget)
                pos = (pos[0] + _sign(dx) * step, pos[1])
                budget -= step
            dy = target[1] - pos[1]
            if budget > 0 and dy:
                step = min(abs(dy), budget)
                pos = (pos[0], pos[1] + _sign(dy) * step)
                budget -= step
            break
        return pos, route

    def estimate_ticks(self, start: Point, waypoints: List[Point],
                       speed: int) -> int:
        """Estimate the number of ticks needed to follow ``waypoints``.

        Args:
            start: Starting position.
            waypoints: Planned waypoints.
            speed: Rider speed in units per tick.

        Returns:
            Number of ticks, rounded up.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        total = 0
        current = start
        for wp in waypoints:
            total += manhattan(current, wp)
            current = wp
        return math.ceil(total / speed)

    def route_cells(self, start: Point, waypoints: List[Point]) -> List[Cell]:
        """Return the unique grid cells crossed by a planned route.

        Args:
            start: Starting position.
            waypoints: Planned waypoints.

        Returns:
            Ordered list of unique ``(gx, gy)`` cells.
        """
        cells: List[Cell] = []
        current = start
        for wp in waypoints:
            for point in _segment_samples(current, wp):
                cell = point_to_cell(point)
                if cell not in cells:
                    cells.append(cell)
            current = wp
        if not cells:
            cells.append(point_to_cell(start))
        return cells
