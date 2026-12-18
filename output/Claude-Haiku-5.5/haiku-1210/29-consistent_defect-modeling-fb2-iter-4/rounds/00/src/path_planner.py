"""Grid geometry and route planning on the 800x800 street map.

The map is an 8x8 grid of 100x100 cells. Every point whose x or y coordinate
is a multiple of 100 lies on a street. Restaurant and customer locations are
snapped to the street intersections (multiples of 100 on both axes), so all
routes consist of axis-aligned street segments.
"""

import logging
import math
from typing import List, Optional, Sequence, Tuple

logger = logging.getLogger(__name__)

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = 8


def clamp(value: int, low: int, high: int) -> int:
    """Clamp an integer into the inclusive range [low, high]."""
    return max(low, min(high, value))


def snap_to_cell(value: int) -> int:
    """Convert a raw coordinate to the top-left corner of its grid cell.

    Values are first clamped to the map range 0-800, then rounded down to
    the nearest multiple of 100 (``(value // 100) * 100``).
    """
    clamped = clamp(int(value), 0, MAP_SIZE)
    return (clamped // CELL_SIZE) * CELL_SIZE


def normalize_point(point: Sequence[int]) -> Point:
    """Snap an (x, y) pair to the top-left corner of its grid cell."""
    x, y = point
    return snap_to_cell(x), snap_to_cell(y)


def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def euclidean(a: Sequence[int], b: Sequence[int]) -> float:
    """Return the Euclidean distance between two points."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


def is_street_point(x: int, y: int) -> bool:
    """Return True if the point lies on a street (grid line) inside the map."""
    if not (0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE):
        return False
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def is_location_point(x: int, y: int) -> bool:
    """Return True if the point is a restaurant/customer location (intersection)."""
    return (0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE
            and x % CELL_SIZE == 0 and y % CELL_SIZE == 0)


class Cell:
    """A single 100x100 cell of the grid.

    Attributes:
        grid_x: Column index of the cell (0-based).
        grid_y: Row index of the cell (0-based).
        is_street: True if the cell borders a street (all cells do).
        is_location: True if a restaurant or customer is at this cell.
    """

    def __init__(self, grid_x: int, grid_y: int,
                 is_street: bool = True, is_location: bool = False) -> None:
        self.grid_x = grid_x
        self.grid_y = grid_y
        self.is_street = is_street
        self.is_location = is_location

    def __repr__(self) -> str:
        return (f"Cell({self.grid_x}, {self.grid_y}, "
                f"street={self.is_street}, location={self.is_location})")


class Grid:
    """The 8x8 grid of cells representing the city map.

    Attributes:
        width: Number of cell columns.
        height: Number of cell rows.
        cell_size: Side length of one cell in map units.
        cells: List of all 64 Cell objects.
    """

    def __init__(self, width: int = GRID_CELLS, height: int = GRID_CELLS,
                 cell_size: int = CELL_SIZE) -> None:
        self.width = width
        self.height = height
        self.cell_size = cell_size
        self.cells: List[Cell] = [
            Cell(gx, gy) for gy in range(height) for gx in range(width)
        ]
        self._index = {(c.grid_x, c.grid_y): c for c in self.cells}

    def cell_at(self, x: int, y: int) -> Cell:
        """Return the cell that contains the map point (x, y)."""
        gx = clamp(x // self.cell_size, 0, self.width - 1)
        gy = clamp(y // self.cell_size, 0, self.height - 1)
        return self._index[(gx, gy)]

    def mark_location(self, x: int, y: int) -> None:
        """Flag the cell containing (x, y) as holding a restaurant/customer."""
        self.cell_at(x, y).is_location = True

    def __len__(self) -> int:
        return len(self.cells)


class PathPlanner:
    """Grid-based route planner.

    Routes prefer streets: a route between two intersections is an L-shaped
    path made of two axis-aligned street segments, or a straight segment when
    the rider is directly above/below or beside the target (special case).
    Riders never block each other, so path conflicts cannot create deadlocks;
    the planner is stateless and deterministic.

    Attributes:
        grid_size: Number of cells per side.
        grid: The Grid instance this planner navigates.
    """

    def __init__(self, grid_size: int = GRID_CELLS) -> None:
        self.grid_size = grid_size
        self.grid = Grid(grid_size, grid_size, CELL_SIZE)

    def plan_route(self, start: Sequence[int],
                   goal: Sequence[int]) -> Tuple[List[Point], bool]:
        """Plan a street route from ``start`` to ``goal``.

        Args:
            start: Current (x, y) position.
            goal: Target (x, y) position.

        Returns:
            A tuple ``(waypoints, special_case)``. ``waypoints`` is the list
            of corner/end points still to be reached (empty if already there).
            ``special_case`` is True when the goal is directly above/below or
            beside the start, so the rider moves in a straight line.

        Raises:
            ValueError: If either endpoint is not on the street grid.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return [], False
        if not (is_street_point(*start) and is_street_point(*goal)):
            raise ValueError(f"Route endpoints must lie on streets: "
                             f"{start} -> {goal}")
        if start[0] == goal[0] or start[1] == goal[1]:
            return [goal], True
        corner = (goal[0], start[1])
        if not is_street_point(*corner):
            corner = (start[0], goal[1])
        return [corner, goal], False

    def nearest_index(self, start: Sequence[int],
                      points: Sequence[Sequence[int]]) -> Optional[int]:
        """Return the index of the point closest (Manhattan) to ``start``.

        Returns None when ``points`` is empty.
        """
        if not points:
            return None
        best_index = 0
        best_dist = manhattan(start, points[0])
        for index, point in enumerate(points[1:], start=1):
            dist = manhattan(start, point)
            if dist < best_dist:
                best_index, best_dist = index, dist
        return best_index

    def plan_multi_destination(
            self, start: Sequence[int],
            stops: Sequence[Sequence[int]]) -> Tuple[List[Point], List[Point]]:
        """Optimise the visiting order of several stops (greedy nearest-first).

        Args:
            start: Starting (x, y) position.
            stops: Destinations to visit.

        Returns:
            ``(ordered_stops, route)`` where ``route`` is the concatenated list
            of waypoints visiting the stops in the optimised order.
        """
        remaining = [(int(p[0]), int(p[1])) for p in stops]
        current = (int(start[0]), int(start[1]))
        ordered: List[Point] = []
        route: List[Point] = []
        while remaining:
            index = self.nearest_index(current, remaining)
            stop = remaining.pop(index)
            leg, _ = self.plan_route(current, stop)
            route.extend(leg)
            ordered.append(stop)
            current = stop
        return ordered, route


default_planner = PathPlanner()
