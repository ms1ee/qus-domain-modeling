"""Grid-based path planning for the 800x800 map (8x8 cells of 100 units).

Streets are the grid lines where ``x % 100 == 0`` or ``y % 100 == 0``.
Routes are built from axis-aligned legs only, so a rider always moves
horizontally or vertically (right-angle turns and straight-line movement).
When two candidate single-corner routes exist, the one whose legs run along
streets is preferred. Riders do not reserve cells, so no riders can block
each other and no circular wait (deadlock) can form.
"""

from typing import List, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100


class PathPlanner:
    """Plans axis-aligned routes between two points on the map."""

    @staticmethod
    def is_street(x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line).

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def is_straight(start: Point, goal: Point) -> bool:
        """Return True if ``goal`` is directly above/below or beside ``start``.

        This is the special case where the rider can move in a single straight
        line without choosing a turning point.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    @staticmethod
    def _segment_on_street(a: Point, b: Point) -> bool:
        """Return True if the axis-aligned segment a->b runs along a street."""
        if a[1] == b[1]:
            return a[1] % CELL_SIZE == 0
        return a[0] % CELL_SIZE == 0

    @classmethod
    def _score(cls, start: Point, corner: Point, goal: Point) -> int:
        """Count how many legs of the route run along streets."""
        score = 0
        if cls._segment_on_street(start, corner):
            score += 1
        if cls._segment_on_street(corner, goal):
            score += 1
        return score

    @classmethod
    def plan(cls, start: Point, goal: Point) -> List[Point]:
        """Compute waypoints from ``start`` to ``goal``.

        The returned list excludes ``start`` and always ends with ``goal``
        (unless the two points are identical, in which case it is empty).
        Every consecutive pair of points differs in only one coordinate.

        Args:
            start: Current (x, y) position.
            goal: Destination (x, y) position.

        Returns:
            List of (x, y) waypoints.
        """
        if start == goal:
            return []
        if cls.is_straight(start, goal):
            return [goal]

        sx, sy = start
        gx, gy = goal
        corner_horizontal = (gx, sy)  # move along x first, then y
        corner_vertical = (sx, gy)  # move along y first, then x

        score_h = cls._score(start, corner_horizontal, goal)
        score_v = cls._score(start, corner_vertical, goal)
        corner = corner_horizontal if score_h >= score_v else corner_vertical
        return [corner, goal]
