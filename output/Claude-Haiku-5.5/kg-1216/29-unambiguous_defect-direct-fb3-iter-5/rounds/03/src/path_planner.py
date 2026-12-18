"""Grid-based path planning for the food delivery simulator.

The map is an 800x800 coordinate system divided into an 8x8 grid of 100x100
cells. Per the PRD, points at integer hundreds (both coordinates multiples of
100) are restaurant/customer locations, and every other point is a road.
Routes consist of axis-aligned segments with right-angle turns, and prefer
travelling along grid lines (streets) when possible.
"""

import math

from config import CELL_SIZE, GRID_SIZE


class GridMap:
    """Describes the street layout of the 8x8 grid map.

    Attributes:
        grid_size: Number of cells per row/column (8).
        cell_size: Side length of one cell in coordinate units (100).
        map_size: Full side length of the map in coordinate units (800).
    """

    def __init__(self, grid_size=GRID_SIZE, cell_size=CELL_SIZE):
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.map_size = grid_size * cell_size

    def in_bounds(self, x, y):
        """Return True if the point lies inside the map (inclusive bounds)."""
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_road(self, x, y):
        """Return True if the point is a road point.

        Per the PRD, every in-bounds point that is not an integer-hundred
        location is part of the road network.
        """
        return self.in_bounds(x, y) and not self.is_location(x, y)

    def is_street(self, x, y):
        """Return True if the point lies exactly on a grid line (a street)."""
        return self.in_bounds(x, y) and (
            x % self.cell_size == 0 or y % self.cell_size == 0
        )

    def is_location(self, x, y):
        """Return True if the point is a restaurant/customer location."""
        return (
            self.in_bounds(x, y)
            and x % self.cell_size == 0
            and y % self.cell_size == 0
        )

    def intersections(self):
        """Return all street intersection points as (x, y) tuples."""
        step = self.cell_size
        return [
            (i * step, j * step)
            for i in range(self.grid_size + 1)
            for j in range(self.grid_size + 1)
        ]

    def cell_of(self, x, y):
        """Return the (col, row) index of the cell containing the point.

        Points on the far edge are assigned to the last cell.
        """
        col = min(max(x // self.cell_size, 0), self.grid_size - 1)
        row = min(max(y // self.cell_size, 0), self.grid_size - 1)
        return col, row

    def cell_center(self, x, y):
        """Return the center point of the cell containing (x, y).

        Uses ``center = (grid // 100) * 100 + 50`` for each axis.
        """
        col, row = self.cell_of(x, y)
        half = self.cell_size // 2
        return col * self.cell_size + half, row * self.cell_size + half


class PathPlanner:
    """Computes street-following routes between points on the grid.

    Special cases handled:
        * Same row or column (directly above/below/left/right): a straight
          single-segment route.
        * Start on a horizontal street: travel along it first, then turn.
        * Start on a vertical street: travel along it first, then turn.
        * Start at an interior road point: leave horizontally, then turn.
        * Start equal to goal: an empty route.
    """

    def __init__(self, grid_map=None):
        self.grid = grid_map if grid_map is not None else GridMap()

    @staticmethod
    def distance(a, b):
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def route_length(points):
        """Return the total Manhattan length of a polyline of points."""
        return sum(
            PathPlanner.distance(a, b) for a, b in zip(points, points[1:])
        )

    @staticmethod
    def estimate_ticks(length, speed):
        """Return the number of ticks needed to travel ``length`` units."""
        if speed <= 0:
            return 0
        return math.ceil(length / speed)

    def plan(self, start, goal):
        """Compute waypoints from ``start`` to ``goal`` along roads.

        Args:
            start: (x, y) current position, which must be a road point.
            goal: (x, y) destination, which must be a location point.

        Returns:
            A list of waypoints (excluding ``start``) ending at ``goal``.
            The list is empty when ``start`` equals ``goal``.

        Raises:
            ValueError: If the start is off the map or the goal is not a
                valid location.
        """
        sx, sy = start
        gx, gy = goal
        if not self.grid.is_road(sx, sy):
            raise ValueError(f"start {start} is not on a road")
        if not self.grid.is_location(gx, gy):
            raise ValueError(f"goal {goal} is not a valid location")

        if (sx, sy) == (gx, gy):
            return []
        # Directly above/below or left/right: one straight segment.
        if sx == gx or sy == gy:
            return [(gx, gy)]
        # Travel along the current horizontal street, then turn.
        if sy % self.grid.cell_size == 0:
            return [(gx, sy), (gx, gy)]
        # Travel along the current vertical street, then turn.
        if sx % self.grid.cell_size == 0:
            return [(sx, gy), (gx, gy)]
        # Interior road point: leave horizontally to the goal column, then turn.
        return [(gx, sy), (gx, gy)]
