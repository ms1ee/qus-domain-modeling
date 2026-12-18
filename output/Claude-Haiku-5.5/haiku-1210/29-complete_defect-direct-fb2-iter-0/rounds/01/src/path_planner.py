"""Grid-based path planning for the food delivery simulator.

The map is an 800x800 unit area divided into 100x100 cells. Streets run
along the grid lines (coordinates that are multiples of the cell size).
Riders prefer routes that travel along streets, use right-angle turns and
straight-line movement, and make a short final approach into a cell centre
when a destination lies inside a block.
"""

import logging
from typing import List, Optional, Sequence, Tuple

from config import CONFIG

Point = Tuple[int, int]

logger = logging.getLogger("dispatch.path")


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point ``(x, y)``.
        b: Second point ``(x, y)``.

    Returns:
        The sum of absolute coordinate differences.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class PathPlanner:
    """Plans axis-aligned routes that prefer the street grid."""

    def __init__(
        self,
        map_size: Optional[int] = None,
        cell_size: Optional[int] = None,
    ) -> None:
        """Create a planner for the given map geometry.

        Args:
            map_size: Side length of the square map in units.
            cell_size: Side length of one grid cell in units.
        """
        self.map_size = int(map_size or CONFIG["map_size"])
        self.cell_size = int(cell_size or CONFIG["cell_size"])

    def is_on_street(self, point: Point) -> bool:
        """Return True if the point lies on a street (grid line).

        Args:
            point: Point ``(x, y)`` to test.

        Returns:
            True when ``x`` or ``y`` is a multiple of the cell size.
        """
        x, y = point
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def _segment_on_street(self, a: Point, b: Point) -> bool:
        """Return True if an axis-aligned segment runs along a street."""
        if a[1] == b[1]:
            return a[1] % self.cell_size == 0
        if a[0] == b[0]:
            return a[0] % self.cell_size == 0
        return False

    def snap_to_street(self, point: Point) -> Point:
        """Return the nearest street point reachable by one axis move.

        Args:
            point: Point to snap.

        Returns:
            The point itself if it is already on a street, otherwise the
            closest of the four grid lines bounding its cell.
        """
        if self.is_on_street(point):
            return point
        x, y = point
        c = self.cell_size
        lo_x = (x // c) * c
        hi_x = lo_x + c
        lo_y = (y // c) * c
        hi_y = lo_y + c
        candidates = [(lo_x, y), (hi_x, y), (x, lo_y), (x, hi_y)]
        candidates = [
            (min(max(px, 0), self.map_size), min(max(py, 0), self.map_size))
            for px, py in candidates
        ]
        return min(candidates, key=lambda p: manhattan(p, point))

    def _choose_corner(self, s: Point, g: Point) -> Optional[Point]:
        """Pick the turning point that keeps both legs on streets.

        Returns None when both points share an axis and a straight segment
        can be used.
        """
        if s[0] == g[0] or s[1] == g[1]:
            return None
        candidates = [(s[0], g[1]), (g[0], s[1])]

        def score(corner: Point) -> int:
            return int(self._segment_on_street(s, corner)) + int(
                self._segment_on_street(corner, g)
            )

        return max(candidates, key=score)

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Compute waypoints from ``start`` to ``goal``.

        The route is: optional snap onto a street, street travel with at most
        one right-angle turn, and an optional final approach to the goal.
        The start point itself is not included in the result; the goal is
        always the last element unless start equals goal.

        Args:
            start: Current position of the rider.
            goal: Destination point.

        Returns:
            A list of axis-aligned waypoints (possibly empty).
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []

        s = self.snap_to_street(start)
        g = self.snap_to_street(goal)
        points: List[Point] = []
        if s != start:
            points.append(s)
        if g != s:
            corner = self._choose_corner(s, g)
            if corner is not None and corner not in (s, g):
                points.append(corner)
            points.append(g)
        if goal != g:
            points.append(goal)
        return points

    def plan_sequence(self, start: Point, destinations: Sequence[Point]) -> List[Point]:
        """Plan a continuous route visiting destinations in the given order.

        Used for multi-destination paths such as restaurant then customer.

        Args:
            start: Starting position.
            destinations: Ordered list of points to visit.

        Returns:
            Concatenated waypoints for all legs.
        """
        path: List[Point] = []
        current = (int(start[0]), int(start[1]))
        for destination in destinations:
            leg = self.plan(current, destination)
            path.extend(leg)
            if leg:
                current = leg[-1]
        return path

    def path_length(self, start: Point, points: Sequence[Point]) -> int:
        """Return the total Manhattan length of a waypoint sequence.

        Args:
            start: Position the route starts from.
            points: Waypoints in travel order.

        Returns:
            Total distance in units.
        """
        total = 0
        current = start
        for point in points:
            total += manhattan(current, point)
            current = point
        return total
