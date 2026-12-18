"""Grid-based path planning for riders.

The map is an 800x800 unit area divided into 100x100 cells. Streets lie on
the grid lines (coordinates that are multiples of 100). Riders always travel
along streets using right-angle turns. The planner produces waypoint lists;
each waypoint is an axis-aligned corner or the final goal.
"""

import itertools
import logging
from typing import Iterable, List, Optional, Set, Tuple

from config import CELL_SIZE, MAP_SIZE

logger = logging.getLogger("dispatch.path_planner")

Point = Tuple[int, int]


class PathPlanner:
    """Compute street-following routes on the grid.

    Route rules:
        * A horizontal-first route is valid when the start lies on a
          horizontal street (``y`` is a multiple of the cell size).
        * A vertical-first route is valid when the start lies on a vertical
          street (``x`` is a multiple of the cell size).
        * Among valid routes, the one that crosses the fewest occupied points
          (positions of other riders) is chosen, which reduces path conflicts.
        * Targets directly above or below the start produce a straight line.
        * Riders never block each other, so no deadlock can occur.
    """

    def __init__(self, map_size: int = MAP_SIZE, cell_size: int = CELL_SIZE) -> None:
        """Create a planner for the given map geometry.

        Args:
            map_size: Side length of the square map in units.
            cell_size: Side length of one grid cell in units.
        """
        self.map_size = map_size
        self.cell_size = cell_size

    def is_on_street(self, point: Point) -> bool:
        """Return True if ``point`` lies on a street (grid line).

        Args:
            point: ``(x, y)`` coordinates.
        """
        x, y = point
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_intersection(self, point: Point) -> bool:
        """Return True if ``point`` is a grid intersection.

        Args:
            point: ``(x, y)`` coordinates.
        """
        x, y = point
        return x % self.cell_size == 0 and y % self.cell_size == 0

    @staticmethod
    def _dedupe(points: Iterable[Point]) -> List[Point]:
        """Remove consecutive duplicate points from a list.

        Args:
            points: Ordered points.

        Returns:
            A new list without consecutive duplicates.
        """
        result: List[Point] = []
        for point in points:
            if not result or result[-1] != point:
                result.append(point)
        return result

    def _candidate_routes(self, start: Point, goal: Point) -> List[List[Point]]:
        """Build the valid street-following candidate routes.

        Args:
            start: Current position (includes the start point as element 0).
            goal: Destination intersection.

        Returns:
            A list of candidate routes, each starting with ``start``.
        """
        sx, sy = start
        gx, gy = goal
        routes: List[List[Point]] = []
        if sy % self.cell_size == 0:
            routes.append(self._dedupe([start, (gx, sy), goal]))
        if sx % self.cell_size == 0:
            routes.append(self._dedupe([start, (sx, gy), goal]))
        return routes

    def plan(self, start: Point, goal: Point, occupied: Optional[Set[Point]] = None) -> List[Point]:
        """Plan a street route from ``start`` to ``goal``.

        Args:
            start: Current ``(x, y)`` position of the rider.
            goal: Destination ``(x, y)`` (normally a grid intersection).
            occupied: Points occupied by other riders; routes crossing them
                are penalised.

        Returns:
            Ordered waypoints excluding ``start`` and ending at ``goal``.
            An empty list means the rider is already at ``goal``.
        """
        occupied = occupied or set()
        if start == goal:
            return []
        candidates = self._candidate_routes(start, goal)
        if not candidates:
            logger.warning("Start %s is off-street; using direct L-route", start)
            candidates = [self._dedupe([start, (goal[0], start[1]), goal])]
        best: Optional[List[Point]] = None
        best_cost = -1
        for route in candidates:
            cost = sum(1 for point in route[1:] if point in occupied)
            if best is None or cost < best_cost:
                best = route
                best_cost = cost
        assert best is not None
        return best[1:]

    def plan_route(
        self,
        start: Point,
        stops: List[Point],
        occupied: Optional[Set[Point]] = None,
    ) -> List[Point]:
        """Plan a continuous route through several stops in the given order.

        Args:
            start: Starting position.
            stops: Ordered list of destinations (e.g. restaurant, customer).
            occupied: Points occupied by other riders.

        Returns:
            Concatenated waypoints for all legs.
        """
        waypoints: List[Point] = []
        current = start
        for stop in stops:
            leg = self.plan(current, stop, occupied)
            waypoints.extend(leg)
            current = stop
        return waypoints

    def best_stop_order(self, start: Point, stops: List[Point]) -> List[Point]:
        """Return the stop permutation with the shortest total path length.

        Useful for multi-destination optimisation when no precedence
        constraints apply. Intended for small numbers of stops.

        Args:
            start: Starting position.
            stops: Destinations to visit.

        Returns:
            The best ordering of ``stops``.
        """
        if len(stops) <= 1:
            return list(stops)
        best_order = list(stops)
        best_length = None
        for permutation in itertools.permutations(stops):
            length = self.route_length(start, list(permutation))
            if best_length is None or length < best_length:
                best_length = length
                best_order = list(permutation)
        return best_order

    def route_length(self, start: Point, waypoints: List[Point]) -> int:
        """Return the total Manhattan length of a waypoint sequence.

        Args:
            start: Starting position.
            waypoints: Ordered waypoints.

        Returns:
            Total travelled distance in units.
        """
        total = 0
        current = start
        for point in waypoints:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = point
        return total
