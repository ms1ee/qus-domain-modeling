"""Grid-based path planning with a street-first preference.

The map is 800x800 units divided into 100x100 cells. Streets are the grid
lines: a point lies on a street when its x or y coordinate is a multiple of
the cell size. Routes are built from axis-aligned segments only (straight
lines and right-angle turns). Between two points the planner chooses the
L-shaped route whose segments run along streets, and it avoids corners that
are occupied by other riders when an alternative exists.

Deadlock and collision avoidance: riders never block each other's movement,
so a rider can never wait for another rider to move. Route choice avoids
shared corner points where possible, which reduces contention.
"""

from __future__ import annotations

from typing import Iterable, Optional

Point = tuple[int, int]


class PathPlanner:
    """Plans axis-aligned routes over the street grid."""

    def __init__(self, cell_size: int = 100, map_size: int = 800) -> None:
        """Create a planner.

        Args:
            cell_size: Side length of one grid cell in units.
            map_size: Side length of the square map in units.

        Raises:
            ValueError: If the sizes are not positive or do not divide evenly.
        """
        if cell_size <= 0 or map_size <= 0 or map_size % cell_size != 0:
            raise ValueError("invalid grid dimensions")
        self.cell_size = cell_size
        self.map_size = map_size

    def is_street(self, point: Point) -> bool:
        """Return True if ``point`` lies on a street (grid line).

        Args:
            point: (x, y) coordinate.
        """
        x, y = point
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def plan(
        self,
        start: Point,
        targets: Iterable[Point],
        occupied: Optional[Iterable[Point]] = None,
    ) -> list[Point]:
        """Plan a continuous route from ``start`` through every target in order.

        This implements multi-destination planning: the legs are chained so
        that the end of one leg is the start of the next.

        Args:
            start: Current (x, y) position.
            targets: Ordered destinations (for example restaurant, then customer).
            occupied: Points currently occupied by other riders.

        Returns:
            A list of waypoints. The last waypoint is the final target. An
            empty list means no movement is needed.
        """
        blocked = set(occupied or ())
        route: list[Point] = []
        current = (int(start[0]), int(start[1]))
        for target in targets:
            goal = (int(target[0]), int(target[1]))
            route.extend(self._plan_leg(current, goal, blocked))
            current = goal
        return route

    def _plan_leg(self, start: Point, goal: Point, blocked: set[Point]) -> list[Point]:
        """Plan a single leg with at most one right-angle turn.

        Args:
            start: Leg start point.
            goal: Leg end point.
            blocked: Points that should be avoided as turning corners.

        Returns:
            Waypoints ending at ``goal``.
        """
        if start == goal:
            return []
        sx, sy = start
        gx, gy = goal
        if sx == gx or sy == gy:
            # Directly above/below or beside the target: straight-line movement.
            return [goal]

        candidates = [(gx, sy), (sx, gy)]  # horizontal-first, vertical-first
        best_corner = candidates[0]
        best_key: Optional[tuple[int, int]] = None
        for index, corner in enumerate(candidates):
            score = 0
            if self._segment_on_street(start, corner):
                score += 2
            if self._segment_on_street(corner, goal):
                score += 2
            if corner in blocked:
                score -= 3
            key = (score, -index)
            if best_key is None or key > best_key:
                best_key = key
                best_corner = corner
        return [best_corner, goal]

    def _segment_on_street(self, a: Point, b: Point) -> bool:
        """Return True if the axis-aligned segment a-b runs along a street.

        Args:
            a: First endpoint.
            b: Second endpoint.
        """
        if a[1] == b[1]:
            return a[1] % self.cell_size == 0
        return a[0] % self.cell_size == 0


def path_length(start: Point, route: Iterable[Point]) -> int:
    """Return the Manhattan length of a route starting at ``start``.

    Args:
        start: Starting point.
        route: Waypoints in travel order.
    """
    total = 0
    px, py = start
    for x, y in route:
        total += abs(x - px) + abs(y - py)
        px, py = x, y
    return total
