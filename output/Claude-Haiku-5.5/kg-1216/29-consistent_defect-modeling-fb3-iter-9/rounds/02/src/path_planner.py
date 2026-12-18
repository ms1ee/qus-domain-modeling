"""Grid-based path planning for riders.

The map is an 800x800 coordinate system divided into 8x8 cells of 100x100
units. Streets are the grid lines where the x or y coordinate is a multiple
of the cell size. Riders always move along streets: horizontal movement is
preferred, and when a rider is directly above or below its target it moves
vertically (the "special case").
"""
from __future__ import annotations

import math

from config import CELL_SIZE, GRID_CELLS, MAP_SIZE

Point = tuple[int, int]


def manhattan_distance(a: Point, b: Point) -> int:
    """Return the Manhattan (street-grid) distance between two points.

    Args:
        a: First point as (x, y).
        b: Second point as (x, y).

    Returns:
        The sum of the absolute differences of the coordinates.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class PathPlanner:
    """Computes single-tick movement steps and multi-stop routes on the grid.

    Attributes:
        map_size: Side length of the square map in units.
        cell_size: Side length of one grid cell in units.
        grid_size: Number of grid cells per side.
    """

    def __init__(
        self,
        map_size: int = MAP_SIZE,
        cell_size: int = CELL_SIZE,
        grid_size: int = GRID_CELLS,
    ) -> None:
        """Create a planner for the given map geometry.

        Args:
            map_size: Map side length in units.
            cell_size: Grid cell side length in units.
            grid_size: Number of cells per side.
        """
        self.map_size = map_size
        self.cell_size = cell_size
        self.grid_size = grid_size

    def is_street_point(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line).

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def snap_to_grid(self, value: int) -> int:
        """Snap a coordinate to the top-left corner of its grid cell.

        The result is clamped to the map bounds ``[0, map_size]``.

        Args:
            value: Raw coordinate value.

        Returns:
            The snapped coordinate.
        """
        snapped = (int(value) // self.cell_size) * self.cell_size
        return max(0, min(snapped, self.map_size))

    def next_position(self, x: int, y: int, tx: int, ty: int, speed: int) -> tuple[int, int, bool]:
        """Compute the position after one tick of movement toward a target.

        Movement follows the streets: when the rider is not yet in the target
        column it moves horizontally along its current street. When it is
        already in the target column (directly above or below the target) it
        moves vertically and the special-case flag is raised. The step length
        never exceeds ``speed`` and never overshoots the target, so the rider
        lands exactly on the target.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            speed: Maximum distance covered in one tick (units).

        Returns:
            A tuple ``(new_x, new_y, special_case)``.

        Raises:
            ValueError: If ``speed`` is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        if x == tx and y == ty:
            return x, y, False
        if x == tx:
            # Directly above or below the target: special vertical movement.
            step = min(speed, abs(ty - y))
            return x, y + (step if ty > y else -step), True
        step = min(speed, abs(tx - x))
        return x + (step if tx > x else -step), y, False

    def plan_route(self, points: list[Point]) -> list[Point]:
        """Build a continuous street route through an ordered list of stops.

        Each consecutive pair of stops is connected by an L-shaped path that
        moves horizontally first and then vertically, which always follows
        the street grid. The result contains every unit point of the route.

        Args:
            points: Ordered stops, e.g. rider position, restaurant, customer.

        Returns:
            The list of points visited, starting with the first stop.
        """
        if not points:
            return []
        route: list[Point] = [points[0]]
        for start, end in zip(points, points[1:]):
            segment = self._l_path(start, end)
            route.extend(segment[1:])
        return route

    @staticmethod
    def _l_path(start: Point, end: Point) -> list[Point]:
        """Return the horizontal-then-vertical path between two points.

        Args:
            start: Starting point.
            end: Ending point.

        Returns:
            Ordered list of points including both endpoints.
        """
        x, y = start
        path: list[Point] = [(x, y)]
        while x != end[0]:
            x += 1 if end[0] > x else -1
            path.append((x, y))
        while y != end[1]:
            y += 1 if end[1] > y else -1
            path.append((x, y))
        return path

    @staticmethod
    def estimate_ticks(distance: int, speed: int) -> int:
        """Estimate how many ticks are needed to cover a distance.

        Args:
            distance: Distance in units.
            speed: Speed in units per tick.

        Returns:
            The number of ticks, rounded up.

        Raises:
            ValueError: If ``speed`` is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        return math.ceil(distance / speed)
