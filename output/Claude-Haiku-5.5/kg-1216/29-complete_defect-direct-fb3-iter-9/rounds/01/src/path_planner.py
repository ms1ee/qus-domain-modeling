"""Grid-based path planning for riders.

The city is an 8x8 grid of 100x100 unit cells. Streets are the grid lines
(coordinates that are multiples of 100). Cell centers (50 + 100k) are the
pickup and drop-off points. Routes are composed of axis-aligned legs only,
so they consist of straight segments joined by right-angle turns.

Route preference: when the start and the goal lie in different rows of cells,
the planner routes through the street line that lies between them and is
closest to the start. This keeps the rider on a street for the horizontal
part of the trip and makes the route Manhattan-optimal.
"""

import logging
from typing import Iterable, List, Sequence, Tuple

from config import CELL_SIZE, MAP_SIZE

Point = Tuple[int, int]

logger = logging.getLogger(__name__)


class PathPlanner:
    """Computes axis-aligned, street-preferring routes on the 800x800 map."""

    def __init__(self, cell_size: int = CELL_SIZE, map_size: int = MAP_SIZE) -> None:
        """Create a planner.

        Args:
            cell_size: Size of one grid cell in map units.
            map_size: Full map size in map units.
        """
        self.cell_size = cell_size
        self.map_size = map_size

    def street_lines(self) -> List[int]:
        """Return the coordinates of all street lines on one axis.

        Returns:
            Sorted list of grid-line coordinates, e.g. ``[0, 100, ..., 800]``.
        """
        return list(range(0, self.map_size + 1, self.cell_size))

    def is_street(self, coordinate: int) -> bool:
        """Return True if ``coordinate`` lies on a street (grid) line."""
        return 0 <= coordinate <= self.map_size and coordinate % self.cell_size == 0

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Plan a route from ``start`` to ``goal``.

        The returned list contains the waypoints *after* ``start`` and ends
        with ``goal``. An empty list means the rider is already at the goal.

        Special cases:
            * Goal directly above/below/left/right of start: straight line.
            * No street between start and goal: one right-angle turn.

        Args:
            start: Current (x, y) position.
            goal: Destination (x, y) position.

        Returns:
            Ordered list of (x, y) waypoints, each reached by an axis-aligned leg.
        """
        sx, sy = start
        gx, gy = goal
        if (sx, sy) == (gx, gy):
            return []
        # Special case: directly above/below or beside the target.
        if sx == gx or sy == gy:
            return [(gx, gy)]

        low, high = sorted((sy, gy))
        candidates = [y for y in self.street_lines() if low < y < high]
        if candidates:
            street_y = min(candidates, key=lambda y: (abs(y - sy), y))
            waypoints = [(sx, street_y), (gx, street_y), (gx, gy)]
        else:
            waypoints = [(gx, sy), (gx, gy)]
        return self._compress(start, waypoints)

    def plan_multi(self, points: Sequence[Point]) -> List[Point]:
        """Plan one continuous route visiting ``points`` in order.

        Used for the restaurant -> customer trip (multi-destination route).

        Args:
            points: Ordered destinations; the first entry is the starting point.

        Returns:
            Waypoints after ``points[0]`` covering every destination.
        """
        if len(points) < 2:
            return []
        path: List[Point] = []
        current = points[0]
        for nxt in points[1:]:
            path.extend(self.plan(current, nxt))
            current = nxt
        return path

    def plan_order_route(self, start: Point, order) -> List[Point]:
        """Return the full pickup-and-delivery route including the start point.

        Args:
            start: Rider position.
            order: Object exposing ``res_pos`` and ``cus_pos``.

        Returns:
            ``[start, waypoints..., restaurant, ..., customer]``.
        """
        return [start] + self.plan_multi([start, order.res_pos, order.cus_pos])

    @staticmethod
    def path_length(points: Iterable[Point]) -> int:
        """Return the total Manhattan length of a polyline.

        Args:
            points: Consecutive points of a route (including its start).

        Returns:
            Sum of Manhattan distances between consecutive points.
        """
        pts = list(points)
        total = 0
        for a, b in zip(pts, pts[1:]):
            total += abs(a[0] - b[0]) + abs(a[1] - b[1])
        return total

    @staticmethod
    def _compress(start: Point, waypoints: List[Point]) -> List[Point]:
        """Remove zero-length legs (duplicate consecutive points).

        Args:
            start: Route origin.
            waypoints: Candidate waypoints.

        Returns:
            Waypoints with no repeated consecutive positions.
        """
        result: List[Point] = []
        current = start
        for point in waypoints:
            if point == current:
                continue
            result.append(point)
            current = point
        return result
