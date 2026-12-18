"""Grid-based path planning for riders.

The map is an 800x800 coordinate system divided into an 8x8 grid of 100x100
cells. Streets are the grid lines (points where x or y is a multiple of 100).
Restaurant and customer locations sit at cell centres (e.g. 50, 150, ...).

Routes are axis-aligned shortest (Manhattan-optimal) paths with at most one
right-angle turn. Among the two possible corners, the planner prefers the one
whose segments run along streets.
"""

from typing import List, Sequence, Tuple

import config

Point = Tuple[int, int]


class PathPlanner:
    """Computes axis-aligned shortest routes on the street grid."""

    @staticmethod
    def cell_center(value: int) -> int:
        """Convert a raw coordinate into the centre of its grid cell.

        Implements ``center = (value // 100) * 100 + 50`` with the cell index
        clamped to the valid 8x8 range, so abnormal values are handled safely.

        Args:
            value: Raw coordinate in the range 0-800.

        Returns:
            The cell-centre coordinate along that axis.
        """
        index = int(value) // config.GRID_CELL
        index = min(max(index, 0), config.GRID_DIM - 1)
        return index * config.GRID_CELL + config.GRID_CELL // 2

    @staticmethod
    def clamp_coordinate(value: int) -> int:
        """Clamp a coordinate into the map range ``[0, MAP_SIZE]``."""
        return min(max(int(value), 0), config.MAP_SIZE)

    @staticmethod
    def is_street_point(x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line)."""
        return x % config.GRID_CELL == 0 or y % config.GRID_CELL == 0

    @staticmethod
    def is_intersection(x: int, y: int) -> bool:
        """Return True if the point is a street intersection."""
        return x % config.GRID_CELL == 0 and y % config.GRID_CELL == 0

    @staticmethod
    def is_street_segment(a: Point, b: Point) -> bool:
        """Return True if an axis-aligned segment runs along a street.

        Args:
            a: Start point.
            b: End point.

        Returns:
            True when the segment is horizontal on a horizontal street or
            vertical on a vertical street.
        """
        if a[1] == b[1]:
            return a[1] % config.GRID_CELL == 0
        if a[0] == b[0]:
            return a[0] % config.GRID_CELL == 0
        return False

    @staticmethod
    def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @classmethod
    def plan(cls, start: Point, goal: Point) -> List[Point]:
        """Plan a shortest axis-aligned route from ``start`` to ``goal``.

        The returned list contains the waypoints after ``start`` and ends with
        ``goal``. An empty list means no movement is required.

        Special cases:
            * Same x (directly above or below) or same y: straight move.
            * Otherwise one right-angle corner is chosen; both corners give a
              Manhattan-optimal route, and the one whose legs lie on streets
              is preferred (horizontal-first on a tie).

        Args:
            start: Current position.
            goal: Destination position.

        Returns:
            List of waypoints (excluding start).
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        sx, sy = start
        gx, gy = goal
        if sx == gx or sy == gy:
            return [goal]
        corner_a = (gx, sy)  # horizontal first
        corner_b = (sx, gy)  # vertical first

        def score(corner: Point) -> int:
            return (
                2 * int(cls.is_street_segment(start, corner))
                + int(cls.is_street_segment(corner, goal))
            )

        corner = corner_a if score(corner_a) >= score(corner_b) else corner_b
        return [corner, goal]

    @staticmethod
    def path_length(points: Sequence[Point]) -> int:
        """Return the total Manhattan length of a polyline of points."""
        total = 0
        for a, b in zip(points, points[1:]):
            total += abs(a[0] - b[0]) + abs(a[1] - b[1])
        return total

    @staticmethod
    def road_points() -> List[Point]:
        """Return every street intersection on the map (9x9 nodes)."""
        step = config.GRID_CELL
        return [
            (i * step, j * step)
            for i in range(config.GRID_DIM + 1)
            for j in range(config.GRID_DIM + 1)
        ]
