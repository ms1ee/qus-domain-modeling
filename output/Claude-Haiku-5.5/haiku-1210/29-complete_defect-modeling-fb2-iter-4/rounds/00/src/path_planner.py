"""Grid-based path planning for the dispatch simulator.

The 800x800 map is divided into an 8x8 grid of 100x100 cells. Locations are
snapped to cell centers (``cell_index * 100 + 50``). Streets run along even
indexed grid rows and columns. Routes are axis-aligned (right-angle turns and
straight segments) and prefer corners that lie on a street cell.
"""

import math
from dataclasses import dataclass, field

import config


def to_cell_index(value):
    """Convert a map coordinate into a grid cell index.

    Values at the upper boundary (800) are clamped into the last cell.

    Args:
        value: Integer coordinate in range 0..800.

    Returns:
        Grid index in range 0..GRID_SIZE-1.
    """
    index = value // config.CELL_SIZE
    return max(0, min(config.GRID_SIZE - 1, index))


def cell_center(value):
    """Return the center coordinate of the cell containing ``value``.

    Implements ``center = (grid // 100) * 100 + 50``.

    Args:
        value: Integer coordinate.

    Returns:
        Integer center coordinate of the containing cell.
    """
    return to_cell_index(value) * config.CELL_SIZE + config.CELL_SIZE // 2


def snap_point(x, y):
    """Snap an (x, y) pair to the nearest grid cell center.

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    return cell_center(x), cell_center(y)


@dataclass
class Cell:
    """A single grid cell.

    Attributes:
        grid_x: Column index.
        grid_y: Row index.
        is_street: True if the cell lies on a street.
    """

    grid_x: int
    grid_y: int
    is_street: bool


class GridMap:
    """8x8 grid map composed of :class:`Cell` objects."""

    def __init__(self, size=config.GRID_SIZE, cell_size=config.CELL_SIZE):
        """Create the grid.

        Args:
            size: Number of cells per side.
            cell_size: Side length of each cell in map units.
        """
        self.width = size
        self.height = size
        self.cell_size = cell_size
        self.cells = [
            [Cell(gx, gy, gx % 2 == 0 or gy % 2 == 0) for gy in range(size)]
            for gx in range(size)
        ]

    def cell_at(self, x, y):
        """Return the cell containing map point (x, y)."""
        return self.cells[to_cell_index(x)][to_cell_index(y)]


@dataclass
class Route:
    """A planned route.

    Attributes:
        path_length: Total Manhattan length of the route in map units.
        estimated_time: Ticks needed at the given speed.
        waypoints: Ordered list of (x, y) points after the start point.
    """

    path_length: int = 0
    estimated_time: int = 0
    waypoints: list = field(default_factory=list)


class PathPlanner:
    """Computes street-preferring, axis-aligned routes on the grid."""

    def __init__(self, grid=None):
        """Create a planner.

        Args:
            grid: Optional :class:`GridMap`; a default one is created if None.
        """
        self.grid = grid or GridMap()

    @staticmethod
    def is_straight(start, goal):
        """Return True when start and goal share an x or y coordinate.

        Such a case means the target is directly above/below or beside the
        rider and only a single straight segment is required.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    def plan(self, start, goal):
        """Plan a route from ``start`` to ``goal``.

        Special cases:
            * Same point: returns an empty list.
            * Directly above/below/beside: a single straight segment.
            * Otherwise: an L-shaped route. The corner is chosen so that it
              lies on a street when possible (street priority).

        Args:
            start: (x, y) tuple.
            goal: (x, y) tuple.

        Returns:
            List of waypoints (x, y), excluding the start point.
        """
        sx, sy = start
        gx, gy = goal
        if (sx, sy) == (gx, gy):
            return []
        if self.is_straight(start, goal):
            return [(gx, gy)]
        horizontal_corner = (gx, sy)
        vertical_corner = (sx, gy)
        h_street = self.grid.cell_at(*horizontal_corner).is_street
        v_street = self.grid.cell_at(*vertical_corner).is_street
        corner = vertical_corner if (v_street and not h_street) else horizontal_corner
        return [corner, (gx, gy)]

    def plan_multi(self, start, stops):
        """Plan a continuous route through several stops in order.

        Args:
            start: (x, y) starting point.
            stops: Ordered list of (x, y) destinations.

        Returns:
            Concatenated list of waypoints.
        """
        points = []
        current = start
        for stop in stops:
            points.extend(self.plan(current, stop))
            current = stop
        return points

    @staticmethod
    def path_length(start, waypoints):
        """Return the total Manhattan length of a waypoint sequence."""
        total = 0
        current = start
        for point in waypoints:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = point
        return total

    def compute_route(self, start, stops, speed):
        """Compute a :class:`Route` through ``stops`` at the given speed.

        Args:
            start: (x, y) starting point.
            stops: Ordered list of (x, y) destinations.
            speed: Units per tick (must be positive).

        Returns:
            A populated :class:`Route`.
        """
        waypoints = self.plan_multi(start, stops)
        length = self.path_length(start, waypoints)
        speed = max(1, int(speed))
        return Route(
            path_length=length,
            estimated_time=int(math.ceil(length / speed)),
            waypoints=waypoints,
        )
