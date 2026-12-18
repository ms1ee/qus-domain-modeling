"""Grid-based path planning on the 800x800 map with 100-unit streets.

Streets are the grid lines: a horizontal segment at y % 100 == 0 or a vertical
segment at x % 100 == 0 lies on a street. The planner produces axis-aligned
legs with at most one right-angle turn and prefers legs on streets.
"""

from typing import Iterable, List, Optional, Sequence, Tuple

from config import CELL_SIZE, MAP_SIZE

Point = Tuple[int, int]

# Extra cost added to a corner that is currently occupied by another rider.
OCCUPIED_PENALTY = 1000


class PathPlanner:
    """Stateless pathfinding helpers for the street grid."""

    @staticmethod
    def validate_point(point: Sequence[int]) -> Point:
        """Validate and normalise a map point.

        Args:
            point: Sequence of two integers (x, y).

        Returns:
            The point as an (x, y) tuple of ints.

        Raises:
            ValueError: If the point is malformed or outside the map.
        """
        if len(point) != 2:
            raise ValueError(f"point must have two components, got {point!r}")
        x, y = int(point[0]), int(point[1])
        if not (0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE):
            raise ValueError(f"point {(x, y)} is outside the 0-{MAP_SIZE} map")
        return (x, y)

    @staticmethod
    def is_on_street(point: Point) -> bool:
        """Return True when the point lies on a grid line (street)."""
        x, y = point
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def cell_of(point: Point) -> Tuple[int, int]:
        """Return the (column, row) grid cell containing a point."""
        x = min(point[0], MAP_SIZE - 1)
        y = min(point[1], MAP_SIZE - 1)
        return (x // CELL_SIZE, y // CELL_SIZE)

    @staticmethod
    def _segment_cost(a: Point, b: Point) -> int:
        """Length of the off-street portion of an axis-aligned segment.

        Args:
            a: Segment start point.
            b: Segment end point.

        Returns:
            Zero when the segment lies on a street, otherwise its length.

        Raises:
            ValueError: If the segment is not axis-aligned.
        """
        if a[1] == b[1]:
            return 0 if a[1] % CELL_SIZE == 0 else abs(b[0] - a[0])
        if a[0] == b[0]:
            return 0 if a[0] % CELL_SIZE == 0 else abs(b[1] - a[1])
        raise ValueError("segment is not axis-aligned")

    @classmethod
    def plan(
        cls,
        start: Sequence[int],
        goal: Sequence[int],
        occupied: Optional[Iterable[Point]] = None,
    ) -> List[Point]:
        """Plan a right-angle path from start to goal.

        Special cases:
            * Start equals goal: empty path.
            * Goal directly above/below or on the same row/column: a single
              straight segment is returned.
            * Otherwise two candidate corners are evaluated (horizontal-first
              and vertical-first). The corner whose legs spend the least
              distance off-street wins. Corners occupied by other riders are
              penalised so riders avoid stacking on the same point.

        Args:
            start: Current position (x, y).
            goal: Target position (x, y).
            occupied: Optional points currently occupied by other riders.

        Returns:
            List of waypoints to visit in order, ending with the goal. The
            start point is not included.
        """
        s = cls.validate_point(start)
        g = cls.validate_point(goal)
        if s == g:
            return []
        if s[0] == g[0] or s[1] == g[1]:
            return [g]

        occupied_set = set(occupied or ())
        corner_a = (g[0], s[1])  # horizontal first
        corner_b = (s[0], g[1])  # vertical first

        candidates = []
        for corner in (corner_a, corner_b):
            cost = cls._segment_cost(s, corner) + cls._segment_cost(corner, g)
            if corner in occupied_set:
                cost += OCCUPIED_PENALTY
            candidates.append((cost, corner))
        candidates.sort(key=lambda item: item[0])  # stable: ties keep corner_a
        return [candidates[0][1], g]

    @staticmethod
    def path_length(start: Sequence[int], waypoints: Sequence[Sequence[int]]) -> int:
        """Compute the total Manhattan length of a waypoint chain.

        Args:
            start: Starting point.
            waypoints: Ordered waypoints.

        Returns:
            Sum of axis-aligned distances along the chain.
        """
        total = 0
        current = (int(start[0]), int(start[1]))
        for point in waypoints:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = (int(point[0]), int(point[1]))
        return total
