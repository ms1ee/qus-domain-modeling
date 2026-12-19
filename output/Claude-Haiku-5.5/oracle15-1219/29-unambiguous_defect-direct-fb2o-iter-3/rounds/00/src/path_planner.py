"""Grid-based path planning on the 8x8 street network.

Streets are the lines where x or y is a multiple of 100. Restaurants,
customers and rider waypoints are street intersections (both coordinates are
multiples of 100). Paths are built from right-angle segments along streets.
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from config import CELL_SIZE, MAP_SIZE

Point = Tuple[int, int]

_CACHE_LIMIT = 10000


def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point as (x, y).
        b: Second point as (x, y).

    Returns:
        The sum of absolute coordinate differences.
    """
    return abs(int(a[0]) - int(b[0])) + abs(int(a[1]) - int(b[1]))


class PathPlanner:
    """Plans right-angle paths along the street network.

    The planner works on intersections and expands them into unit steps so
    that every returned point lies on a street and is at integer coordinates.
    """

    def __init__(self, size: int = MAP_SIZE, step: int = CELL_SIZE) -> None:
        """Create a planner for a square map.

        Args:
            size: Map side length in units.
            step: Spacing between street lines in units.
        """
        self.size = size
        self.step = step
        self._cache: Dict[Tuple[Point, Point], List[Point]] = {}

    def is_valid_point(self, x: int, y: int) -> bool:
        """Return True if the point lies inside the map bounds."""
        return 0 <= x <= self.size and 0 <= y <= self.size

    def is_on_road(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line)."""
        return self.is_valid_point(x, y) and (x % self.step == 0 or y % self.step == 0)

    def is_intersection(self, x: int, y: int) -> bool:
        """Return True if the point is a street intersection."""
        return self.is_valid_point(x, y) and x % self.step == 0 and y % self.step == 0

    def snap_to_intersection(self, x: int, y: int) -> Point:
        """Snap an arbitrary point to the nearest street intersection.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            The nearest intersection, clamped to the map bounds.
        """
        sx = max(0, min(self.size, int(round(x / self.step)) * self.step))
        sy = max(0, min(self.size, int(round(y / self.step)) * self.step))
        return sx, sy

    def all_intersections(self) -> List[Point]:
        """Return every street intersection, nearest to the map centre first.

        The centre-first ordering is used to spread riders across the map at
        spawn time.
        """
        values = list(range(0, self.size + 1, self.step))
        nodes = [(x, y) for x in values for y in values]
        centre = (self.size // 2, self.size // 2)
        nodes.sort(key=lambda p: (manhattan(p, centre), p))
        return nodes

    def plan(
        self,
        start: Sequence[int],
        goal: Sequence[int],
        avoid: Optional[Iterable[Point]] = None,
    ) -> List[Point]:
        """Compute a unit-step path from start to goal along streets.

        Straight moves (goal directly above, below, left or right of the
        start) are taken directly. Otherwise two right-angle routes exist; the
        one crossing fewer points in ``avoid`` (occupied by other riders) is
        chosen, with horizontal-first as the tie-break.

        Args:
            start: Start intersection (x, y).
            goal: Goal intersection (x, y).
            avoid: Optional set of points occupied by other riders.

        Returns:
            Ordered list of points after ``start`` up to and including
            ``goal``. Empty if start equals goal.

        Raises:
            ValueError: If start or goal is not a street intersection.
        """
        start_pt = (int(start[0]), int(start[1]))
        goal_pt = (int(goal[0]), int(goal[1]))
        for point in (start_pt, goal_pt):
            if not self.is_intersection(*point):
                raise ValueError(f"{point} is not a street intersection")
        if start_pt == goal_pt:
            return []

        key = (start_pt, goal_pt)
        if avoid is None and key in self._cache:
            return list(self._cache[key])

        if start_pt[0] == goal_pt[0] or start_pt[1] == goal_pt[1]:
            corners = [start_pt, goal_pt]
        else:
            horizontal = [start_pt, (goal_pt[0], start_pt[1]), goal_pt]
            vertical = [start_pt, (start_pt[0], goal_pt[1]), goal_pt]
            corners = horizontal
            if avoid is not None:
                blocked = set(avoid)
                if self._overlap(vertical, blocked) < self._overlap(horizontal, blocked):
                    corners = vertical

        points: List[Point] = []
        for a, b in zip(corners, corners[1:]):
            points.extend(self._unit_steps(a, b))

        if avoid is None and len(self._cache) < _CACHE_LIMIT:
            self._cache[key] = list(points)
        return points

    def _overlap(self, corners: List[Point], blocked: set) -> int:
        """Count how many points of a candidate route are occupied."""
        count = 0
        for a, b in zip(corners, corners[1:]):
            count += sum(1 for p in self._unit_steps(a, b) if p in blocked)
        return count

    @staticmethod
    def _unit_steps(a: Point, b: Point) -> List[Point]:
        """Expand a straight or right-angle segment into unit steps.

        Only the first axis that differs is moved first; ``a`` is excluded
        and ``b`` is included.
        """
        x, y = a
        points: List[Point] = []
        if x != b[0]:
            dx = 1 if b[0] > x else -1
            while x != b[0]:
                x += dx
                points.append((x, y))
        if y != b[1]:
            dy = 1 if b[1] > y else -1
            while y != b[1]:
                y += dy
                points.append((x, y))
        return points
