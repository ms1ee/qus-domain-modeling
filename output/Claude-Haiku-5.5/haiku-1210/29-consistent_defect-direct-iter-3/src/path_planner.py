"""Grid-based path planning on the 800x800 street map.

The map is divided into 8x8 cells of 100x100 units. Lines whose coordinate
is a multiple of 100 are streets; all integer-hundred points are
intersections (restaurant/customer locations). Routes always follow streets
using straight segments and right-angle turns.
"""

from typing import Iterable, List, Sequence, Tuple

MAP_SIZE = 800
CELL_SIZE = 100

Point = Tuple[int, int]


class PathPlanner:
    """Computes street-following routes between map points."""

    @staticmethod
    def to_point(value: Sequence[int]) -> Point:
        """Convert a 2-element sequence to an integer point tuple."""
        return (int(value[0]), int(value[1]))

    @staticmethod
    def is_in_bounds(point: Point) -> bool:
        """Return True if the point lies within the map bounds."""
        x, y = point
        return 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE

    @staticmethod
    def is_on_street(point: Point) -> bool:
        """Return True if the point lies on a street (grid line)."""
        x, y = point
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def _segment_on_street(a: Point, b: Point) -> bool:
        """Return True if an axis-aligned segment lies on a street."""
        if a[0] == b[0]:
            return a[0] % CELL_SIZE == 0
        if a[1] == b[1]:
            return a[1] % CELL_SIZE == 0
        return False

    @classmethod
    def plan(cls, start: Sequence[int], goal: Sequence[int]) -> List[Point]:
        """Plan a street route from ``start`` to ``goal``.

        Special cases:
            * Start and goal identical: empty route.
            * Goal directly above/below/left/right on a street: straight line.
            * Otherwise a single right-angle turn is used, preferring the
              horizontal-first corner when both are valid.

        Args:
            start: Current position (x, y).
            goal: Target position (x, y).

        Returns:
            List of waypoints excluding the start point and ending with goal.

        Raises:
            ValueError: If a point is out of bounds or no street route exists.
        """
        s = cls.to_point(start)
        g = cls.to_point(goal)
        if not cls.is_in_bounds(s) or not cls.is_in_bounds(g):
            raise ValueError(f"point out of map bounds: {s} -> {g}")
        if s == g:
            return []
        if cls._segment_on_street(s, g):
            return [g]
        corner_a = (g[0], s[1])
        corner_b = (s[0], g[1])
        for corner in (corner_a, corner_b):
            if cls._segment_on_street(s, corner) and cls._segment_on_street(corner, g):
                return [corner, g]
        raise ValueError(f"no street route from {s} to {g}")

    @classmethod
    def plan_route(cls, start: Sequence[int], stops: Iterable[Sequence[int]]) -> List[Point]:
        """Plan a continuous route through several stops in order.

        Args:
            start: Starting position.
            stops: Ordered destinations (e.g. restaurant, then customer).

        Returns:
            Concatenated list of waypoints.
        """
        route: List[Point] = []
        current = cls.to_point(start)
        for stop in stops:
            leg = cls.plan(current, stop)
            route.extend(leg)
            if leg:
                current = leg[-1]
        return route

    @staticmethod
    def route_length(start: Sequence[int], points: Iterable[Sequence[int]]) -> int:
        """Return the total Manhattan length of a route of waypoints."""
        total = 0
        cur = PathPlanner.to_point(start)
        for p in points:
            nxt = PathPlanner.to_point(p)
            total += abs(nxt[0] - cur[0]) + abs(nxt[1] - cur[1])
            cur = nxt
        return total

    @staticmethod
    def expand_route(start: Sequence[int], points: Iterable[Sequence[int]],
                     step: int = 50) -> List[Point]:
        """Expand waypoints into intermediate points spaced ``step`` apart.

        Used for drawing a route on the ASCII map.
        """
        expanded: List[Point] = []
        cur = PathPlanner.to_point(start)
        for p in points:
            target = PathPlanner.to_point(p)
            x, y = cur
            while (x, y) != target:
                if x != target[0]:
                    x = min(x + step, target[0]) if target[0] > x else max(x - step, target[0])
                elif y != target[1]:
                    y = min(y + step, target[1]) if target[1] > y else max(y - step, target[1])
                expanded.append((x, y))
            cur = target
        return expanded
