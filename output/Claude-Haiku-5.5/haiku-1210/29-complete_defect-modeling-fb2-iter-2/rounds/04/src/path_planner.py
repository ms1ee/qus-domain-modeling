"""Grid geometry helpers and street-following path planning.

The 800x800 map is divided into an 8x8 grid of 100x100 cells. Streets run
along the grid lines (an x or y coordinate that is a multiple of 100). Each
cell is entered and left through its south-west street corner, called its
access point. Riders that start inside a cell first step onto that corner.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field

from config import CELL_SIZE, GRID_SIZE, MAP_SIZE, param

logger = logging.getLogger(__name__)

Point = tuple  # (x, y) integer tuple


@dataclass
class GridCell:
    """A cell of the 8x8 grid together with its centre point.

    Attributes:
        grid_x: Column index of the cell (0-7).
        grid_y: Row index of the cell (0-7).
        center_x: X coordinate of the cell centre.
        center_y: Y coordinate of the cell centre.
        is_street: True when the represented point lies on a street line.
    """

    grid_x: int
    grid_y: int
    center_x: int
    center_y: int
    is_street: bool = False


@dataclass
class Route:
    """A planned route made of street waypoints.

    Attributes:
        total_distance: Total Manhattan length of the route in units.
        estimated_ticks: Number of ticks needed at the planned speed.
        waypoints: Grid cells traversed by the route.
        points: Ordered list of (x, y) turning points, excluding the start.
        special_case: True when the route is a straight line (the target is
            directly above, below, left or right of the start).
    """

    total_distance: int = 0
    estimated_ticks: int = 0
    waypoints: list = field(default_factory=list)
    points: list = field(default_factory=list)
    special_case: bool = False


def clamp_coord(value) -> int:
    """Clamp a raw coordinate into the valid map range 0-800.

    Args:
        value: Raw coordinate value.

    Returns:
        Integer coordinate within [0, MAP_SIZE].
    """
    return max(0, min(MAP_SIZE, int(value)))


def grid_index(value) -> int:
    """Return the grid index (0-7) that contains a raw coordinate.

    Coordinates on the far edge (800) are assigned to the last cell.

    Args:
        value: Raw coordinate value.

    Returns:
        Grid index between 0 and GRID_SIZE - 1.
    """
    return min(GRID_SIZE - 1, clamp_coord(value) // CELL_SIZE)


def cell_center(x, y) -> GridCell:
    """Convert a raw coordinate pair into the centre of its grid cell.

    Implements ``center = (grid // 100) * 100 + 50`` on the clamped grid index.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        GridCell describing the cell that contains (x, y).
    """
    gx = grid_index(x)
    gy = grid_index(y)
    half = CELL_SIZE // 2
    return GridCell(gx, gy, gx * CELL_SIZE + half, gy * CELL_SIZE + half, False)


def access_point(x, y) -> Point:
    """Return the street intersection through which a cell is accessed.

    Args:
        x: Raw x coordinate of a location.
        y: Raw y coordinate of a location.

    Returns:
        (x, y) tuple of the south-west street corner of the containing cell.
    """
    return (grid_index(x) * CELL_SIZE, grid_index(y) * CELL_SIZE)


def on_street(point: Point) -> bool:
    """Return True when a point lies on a street (grid line).

    Args:
        point: (x, y) point.

    Returns:
        True if x or y is a multiple of CELL_SIZE.
    """
    return int(point[0]) % CELL_SIZE == 0 or int(point[1]) % CELL_SIZE == 0


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First (x, y) point.
        b: Second (x, y) point.

    Returns:
        Sum of absolute coordinate differences.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def street_cell(point: Point) -> GridCell:
    """Describe the grid cell that contains a map point.

    Args:
        point: (x, y) point on or near the map.

    Returns:
        GridCell whose ``is_street`` flag tells whether the point is on a street.
    """
    x, y = int(point[0]), int(point[1])
    cell = cell_center(x, y)
    cell.is_street = on_street((x, y))
    return cell


class PathPlanner:
    """Grid-based route planner that prefers streets and straight lines."""

    def __init__(self, grid_size: int = GRID_SIZE) -> None:
        """Create a planner.

        Args:
            grid_size: Number of cells per side of the map.
        """
        self.grid_size = grid_size

    @staticmethod
    def _speed(speed) -> int:
        """Return a usable positive speed value."""
        value = speed if speed else param("rider_speed")
        return max(1, int(value))

    def plan(self, start, goal, occupied=None, speed=None) -> Route:
        """Plan a route from ``start`` to ``goal``.

        If the start lies inside a cell rather than on a street, the route first
        steps horizontally to the cell's west edge and then onto its south-west
        street corner. Straight-line movement is used when start and goal share
        a street line. Otherwise two right-angle candidates are evaluated and the
        one that crosses fewer occupied points is chosen.

        Args:
            start: (x, y) current position.
            goal: (x, y) destination point.
            occupied: Optional iterable of (x, y) points held by other riders.
            speed: Movement speed in units per tick (defaults to config).

        Returns:
            Route describing the turning points and estimated travel time.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        speed = self._speed(speed)
        if start == goal:
            return self._build_route(start, [], speed, False)

        entry = []
        origin = start
        if not on_street(start):
            ax, ay = access_point(start[0], start[1])
            entry = [(ax, start[1]), (ax, ay)]
            origin = (ax, ay)

        special = False
        if origin == goal:
            points = []
        elif origin[0] == goal[0] or origin[1] == goal[1]:
            points = [goal]
            special = True
        else:
            occupied_set = set(occupied or ())
            horizontal_first = [(goal[0], origin[1]), goal]
            vertical_first = [(origin[0], goal[1]), goal]
            points = min(
                (horizontal_first, vertical_first),
                key=lambda pts: sum(1 for p in pts if p in occupied_set),
            )
        return self._build_route(start, entry + list(points), speed, special)

    def plan_multi(self, start, stops, speed=None) -> Route:
        """Plan one continuous route that visits several stops in order.

        Used for the restaurant-then-customer path of an order.

        Args:
            start: (x, y) starting position.
            stops: Ordered iterable of (x, y) destinations.
            speed: Movement speed in units per tick (defaults to config).

        Returns:
            Route covering all legs in sequence.
        """
        speed = self._speed(speed)
        origin = (int(start[0]), int(start[1]))
        current = origin
        points: list = []
        for stop in stops:
            leg = self.plan(current, stop, speed=speed)
            points.extend(leg.points)
            current = (int(stop[0]), int(stop[1]))
        return self._build_route(origin, points, speed, False)

    def _build_route(self, start, points, speed, special) -> Route:
        """Assemble a Route object from turning points."""
        total = 0
        previous = start
        for point in points:
            total += manhattan(previous, point)
            previous = point

        cells: list = []
        seen = set()
        for point in [start] + list(points):
            cell = street_cell(point)
            key = (cell.grid_x, cell.grid_y)
            if key not in seen:
                seen.add(key)
                cells.append(cell)

        ticks = math.ceil(total / speed) if total else 0
        return Route(
            total_distance=total,
            estimated_ticks=ticks,
            waypoints=cells,
            points=list(points),
            special_case=special,
        )
