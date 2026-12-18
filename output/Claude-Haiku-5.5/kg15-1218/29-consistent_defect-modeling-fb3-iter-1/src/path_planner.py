"""Grid-based path planning for riders on the street grid.

Streets are the grid lines where an x or y coordinate is a multiple of the
cell size. Order locations are the top-left corners of their grid cells
(points at integer hundreds), which lie on streets. Routes are right-angled
and prefer segments that run along streets. Riders do not reserve road
cells, so they never block each other and deadlock cannot occur.
"""

from typing import List, Tuple

from config import CONFIG

Point = Tuple[int, int]


class PathPlanner:
    """Stateless helper providing coordinate conversion and routing."""

    @staticmethod
    def clamp_cell_index(value: int) -> int:
        """Return the grid cell index for a coordinate, clamped to the map.

        Args:
            value: Coordinate along one axis.

        Returns:
            Index in ``[0, grid_size - 1]``.
        """
        cell = CONFIG["cell_size"]
        max_index = CONFIG["grid_size"] - 1
        return min(max(int(value), 0) // cell, max_index)

    @classmethod
    def to_grid_corner(cls, x: int, y: int) -> Point:
        """Convert input coordinates to the top-left corner of their cell.

        Implements ``grid = (value // cell) * cell``.

        Args:
            x: Input x coordinate.
            y: Input y coordinate.

        Returns:
            Tuple ``(grid_x, grid_y)``.
        """
        cell = CONFIG["cell_size"]
        return (cls.clamp_cell_index(x) * cell,
                cls.clamp_cell_index(y) * cell)

    @staticmethod
    def is_street(x: int, y: int) -> bool:
        """Return True when the point lies on a street grid line.

        Args:
            x: x coordinate.
            y: y coordinate.
        """
        cell = CONFIG["cell_size"]
        return x % cell == 0 or y % cell == 0

    @staticmethod
    def _segment_on_street(start: Point, end: Point) -> bool:
        """Return True when an axis-aligned segment runs along a street."""
        cell = CONFIG["cell_size"]
        if start[1] == end[1]:
            return start[1] % cell == 0
        if start[0] == end[0]:
            return start[0] % cell == 0
        return False

    @classmethod
    def plan_route(cls, start: Point, end: Point) -> List[Point]:
        """Compute right-angle waypoints from ``start`` to ``end``.

        When two L-shaped routes exist, the one whose segments lie on more
        streets is chosen. Ties prefer horizontal movement first.

        Args:
            start: Current position.
            end: Destination.

        Returns:
            Waypoints to visit in order, excluding ``start``. The last
            element is ``end``. Empty when already at the destination.
        """
        sx, sy = start
        ex, ey = end
        if (sx, sy) == (ex, ey):
            return []
        if sx == ex or sy == ey:
            return [(ex, ey)]

        corner_h = (ex, sy)
        corner_v = (sx, ey)
        score_h = (cls._segment_on_street((sx, sy), corner_h)
                   + cls._segment_on_street(corner_h, (ex, ey)))
        score_v = (cls._segment_on_street((sx, sy), corner_v)
                   + cls._segment_on_street(corner_v, (ex, ey)))
        corner = corner_h if score_h >= score_v else corner_v
        return [corner, (ex, ey)]
