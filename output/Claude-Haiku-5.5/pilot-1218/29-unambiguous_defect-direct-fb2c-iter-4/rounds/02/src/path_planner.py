"""Grid-based path planning for riders.

The map is an 800x800 coordinate system divided into an 8x8 grid of 100x100
cells. Streets are the grid lines (points where x or y is a multiple of 100).
Restaurant and customer locations sit at cell centres (e.g. 50, 150, ...).
Routes are axis-aligned. A rider that is off the street network first steps
onto the nearest street, then follows streets (at most one right-angle turn
per leg) to the destination.
"""

from typing import List, Sequence, Tuple

import config

Point = Tuple[int, int]


class PathPlanner:
    """Computes axis-aligned routes on the street grid."""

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
    def nearest_street_entry(cls, start: Point) -> Point:
        """Return the closest street point reachable by one axis-aligned move.

        Args:
            start: An off-street position.

        Returns:
            The nearest street point; vertical adjustment wins ties.
        """
        sx, sy = start
        step = config.GRID_CELL
        snap_y = cls.clamp_coordinate(int(round(sy / step)) * step)
        snap_x = cls.clamp_coordinate(int(round(sx / step)) * step)
        vertical = (sx, snap_y)
        horizontal = (snap_x, sy)
        if abs(sy - snap_y) <= abs(sx - snap_x):
            return vertical
        return horizontal

    @classmethod
    def plan(cls, start: Point, goal: Point) -> List[Point]:
        """Plan a route from ``start`` to ``goal``.

        The returned list contains the waypoints after ``start`` and ends with
        ``goal``. An empty list means no movement is required.

        Special cases:
            * Off-street start: first step onto the nearest street.
            * Directly above or below the target (same x): straight vertical.
            * Same y: straight horizontal.
            * Otherwise a single right-angle corner is chosen, preferring the
              corner whose legs run along streets.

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
        if not cls.is_street_point(start[0], start[1]):
            entry = cls.nearest_street_entry(start)
            if entry == goal:
                return [goal]
            return [entry] + cls._plan_on_street(entry, goal)
        return cls._plan_on_street(start, goal)

    @classmethod
    def _plan_on_street(cls, start: Point, goal: Point) -> List[Point]:
        """Plan a route for a start point that lies on a street."""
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
