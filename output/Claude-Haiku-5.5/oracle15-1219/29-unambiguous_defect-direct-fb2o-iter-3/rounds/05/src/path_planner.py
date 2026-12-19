"""Grid-based path planning on the 8x8 street network.

Streets are the lines where x or y is a multiple of 100. Locations
(restaurants, customers and street intersections) have both coordinates as
multiples of 100. Riders may also stand on road points in the middle of a
block, where exactly one coordinate is a multiple of 100. Paths are built
from right-angle segments along streets.
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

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

    Paths are returned as unit steps so that every point lies on a street at
    integer coordinates.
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
        """Return True if the point is a location (both coordinates on the grid)."""
        return self.is_valid_point(x, y) and x % self.step == 0 and y % self.step == 0

    def is_road_midpoint(self, x: int, y: int) -> bool:
        """Return True for a road point strictly between two locations."""
        if not self.is_on_road(x, y) or self.is_intersection(x, y):
            return False
        return True

    def snap_to_intersection(self, x: int, y: int) -> Point:
        """Snap an arbitrary point to the nearest location.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            The nearest location, clamped to the map bounds.
        """
        sx = max(0, min(self.size, int(round(x / self.step)) * self.step))
        sy = max(0, min(self.size, int(round(y / self.step)) * self.step))
        return sx, sy

    def all_intersections(self) -> List[Point]:
        """Return every location (intersection), nearest to the map centre first."""
        values = list(range(0, self.size + 1, self.step))
        nodes = [(x, y) for x in values for y in values]
        centre = (self.size // 2, self.size // 2)
        nodes.sort(key=lambda p: (manhattan(p, centre), p))
        return nodes

    def all_road_midpoints(self) -> List[Point]:
        """Return every road point strictly between two locations.

        Points are ordered from the map centre outwards, so the first point
        is the closest road point to the centre.
        """
        values = list(range(0, self.size + 1, self.step))
        half = self.step // 2
        nodes: List[Point] = []
        for y in values:  # horizontal streets
            for x in range(half, self.size, self.step):
                nodes.append((x, y))
        for x in values:  # vertical streets
            for y in range(half, self.size, self.step):
                nodes.append((x, y))
        centre = (self.size // 2, self.size // 2)
        nodes.sort(key=lambda p: (manhattan(p, centre), p))
        return nodes

    def plan(
        self,
        start: Sequence[int],
        goal: Sequence[int],
        avoid: Optional[Iterable[Point]] = None,
    ) -> List[Point]:
        """Compute a unit-step path from a road point to a location.

        If the start is a location, the route is planned directly. If the
        start is a mid-block road point, the rider first drives to one of the
        two street endpoints, whichever gives the better route.

        Args:
            start: Current road point or location (x, y).
            goal: Goal location (x, y).
            avoid: Optional set of points occupied by other riders.

        Returns:
            Ordered list of points after ``start`` up to and including
            ``goal``. Empty if start equals goal.

        Raises:
            ValueError: If the start is not on a road or the goal is not a location.
        """
        s = (int(start[0]), int(start[1]))
        g = (int(goal[0]), int(goal[1]))
        if not self.is_intersection(*g):
            raise ValueError(f"goal {g} is not a location on the grid")
        if not self.is_on_road(*s):
            raise ValueError(f"start {s} is not on a road")
        if s == g:
            return []

        blocked: Optional[Set[Point]] = set(avoid) if avoid is not None else None
        if self.is_intersection(*s):
            return self._plan_nodes(s, g, blocked)

        best: List[Point] = []
        best_key = None
        for node in self._exits(s):
            lead = self._unit_steps(s, node)
            rest = self._plan_nodes(node, g, blocked) if node != g else []
            candidate = lead + rest
            overlap = sum(1 for p in candidate if blocked and p in blocked)
            key = (overlap, len(candidate))
            if best_key is None or key < best_key:
                best, best_key = candidate, key
        return best

    def _exits(self, point: Point) -> List[Point]:
        """Return the two street endpoints adjacent to a mid-block point."""
        x, y = point
        if y % self.step == 0:
            low = (x // self.step) * self.step
            high = min(self.size, low + self.step)
            return [(low, y), (high, y)]
        low = (y // self.step) * self.step
        high = min(self.size, low + self.step)
        return [(x, low), (x, high)]

    def _plan_nodes(self, start: Point, goal: Point, blocked: Optional[Set[Point]]) -> List[Point]:
        """Plan between two locations using straight or right-angle routes."""
        if start == goal:
            return []

        key = (start, goal)
        if blocked is None and key in self._cache:
            return list(self._cache[key])

        if start[0] == goal[0] or start[1] == goal[1]:
            corners = [start, goal]  # special case: directly above/below/beside
        else:
            horizontal = [start, (goal[0], start[1]), goal]
            vertical = [start, (start[0], goal[1]), goal]
            corners = horizontal
            if blocked is not None and (
                self._overlap(vertical, blocked) < self._overlap(horizontal, blocked)
            ):
                corners = vertical

        points: List[Point] = []
        for a, b in zip(corners, corners[1:]):
            points.extend(self._unit_steps(a, b))

        if blocked is None and len(self._cache) < _CACHE_LIMIT:
            self._cache[key] = list(points)
        return points

    def _overlap(self, corners: List[Point], blocked: Set[Point]) -> int:
        """Count how many points of a candidate route are occupied."""
        count = 0
        for a, b in zip(corners, corners[1:]):
            count += sum(1 for p in self._unit_steps(a, b) if p in blocked)
        return count

    @staticmethod
    def _unit_steps(a: Point, b: Point) -> List[Point]:
        """Expand a straight or right-angle segment into unit steps.

        ``a`` is excluded and ``b`` is included.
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
