"""Grid-based path planning for riders.

Riders always travel along streets. A route between two points is made of
at most one right-angle corner, and the corner is chosen so that both legs
lie on grid lines. A rider that is not on a street first steps to the nearest
street point. Straight-line moves are used when the start and goal share a
row or column ("directly above or below" the target).
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import List, Optional, Sequence

from grid import MAP_SIZE, Grid, Point

logger = logging.getLogger(__name__)


@dataclass
class Route:
    """A planned route for a rider.

    Attributes:
        route_id: Identifier of the route (the order id it serves).
        estimated_ticks: Estimated travel time in ticks.
        length: Total travel distance in units.
        waypoints: Ordered points, starting with the origin point.
    """

    route_id: int
    estimated_ticks: int
    length: int
    waypoints: List[Point] = field(default_factory=list)


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class PathPlanner:
    """Plans street-following routes on the grid."""

    algorithm_name = "street-first-manhattan"

    def __init__(self, grid: Optional[Grid] = None) -> None:
        """Create a planner bound to ``grid`` (a default grid if omitted)."""
        self.grid = grid if grid is not None else Grid()

    def _check(self, point: Point) -> None:
        """Raise ValueError if ``point`` lies outside the map."""
        if not self.grid.contains(point[0], point[1]):
            raise ValueError(f"Point {point} is outside the map.")

    def is_special_case(self, start: Point, goal: Point) -> bool:
        """Return True if the rider moves in a straight line.

        This covers the case where the goal is directly above or below the
        start (same x) or directly beside it (same y).
        """
        return start[0] == goal[0] or start[1] == goal[1]

    def nearest_street_point(self, point: Point) -> Point:
        """Return the nearest point that lies on a grid line.

        A point already on a street is returned unchanged. Otherwise the
        coordinate closer to a grid line is snapped to that line.

        Args:
            point: Any point inside the map.

        Returns:
            A point where x or y is a multiple of the cell size.
        """
        x, y = point
        cs = self.grid.cell_size
        if x % cs == 0 or y % cs == 0:
            return point
        dx = min(x % cs, cs - x % cs)
        dy = min(y % cs, cs - y % cs)
        if dx <= dy:
            return self._round_to_grid(x), y
        return x, self._round_to_grid(y)

    def _round_to_grid(self, value: int) -> int:
        """Round ``value`` to the nearest grid line inside the map."""
        cs = self.grid.cell_size
        snapped = ((value + cs // 2) // cs) * cs
        return min(max(snapped, 0), MAP_SIZE)

    def _street_route(self, start: Point, goal: Point) -> List[Point]:
        """Return waypoints from a street point to ``goal`` (excluding start)."""
        if start == goal:
            return []
        sx, sy = start
        gx, gy = goal
        if sx == gx or sy == gy:
            return [goal]
        cs = self.grid.cell_size
        # Corner A: horizontal leg on y=sy, vertical leg on x=gx.
        corner_h = (gx, sy)
        # Corner B: vertical leg on x=sx, horizontal leg on y=gy.
        corner_v = (sx, gy)
        h_ok = sy % cs == 0 and gx % cs == 0
        v_ok = sx % cs == 0 and gy % cs == 0
        if h_ok or not v_ok:
            if not h_ok:
                logger.debug("No street-only corner from %s to %s.", start, goal)
            corner = corner_h
        else:
            corner = corner_v
        return [corner, goal]

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Plan waypoints from ``start`` to ``goal`` along streets.

        The returned list excludes ``start`` and ends with ``goal``. An empty
        list means the rider is already at the goal. If ``start`` is not on a
        street, the first waypoint is the nearest street point.

        Args:
            start: Current position.
            goal: Destination.

        Returns:
            A list of waypoints.

        Raises:
            ValueError: If either point is outside the map.
        """
        self._check(start)
        self._check(goal)
        if start == goal:
            return []
        waypoints: List[Point] = []
        current = start
        entry = self.nearest_street_point(start)
        if entry != start:
            waypoints.append(entry)
            current = entry
        if current == goal:
            return waypoints
        waypoints.extend(self._street_route(current, goal))
        return waypoints

    def plan_sequence(self, start: Point, stops: Sequence[Point]) -> List[Point]:
        """Plan one continuous path through several stops in order.

        This implements the multi-destination path (e.g. restaurant then
        customer) as a single chain of street segments.

        Args:
            start: Starting position.
            stops: Ordered destinations.

        Returns:
            All waypoints of the chained route, excluding ``start``.
        """
        waypoints: List[Point] = []
        current = start
        for stop in stops:
            waypoints.extend(self.plan(current, stop))
            current = stop
        return waypoints

    @staticmethod
    def path_length(start: Point, waypoints: Sequence[Point]) -> int:
        """Return the total Manhattan length of a waypoint chain."""
        total = 0
        current = start
        for point in waypoints:
            total += manhattan(current, point)
            current = point
        return total

    @staticmethod
    def estimate_ticks(length: int, speed: int) -> int:
        """Return the number of ticks needed to cover ``length`` units.

        Args:
            length: Distance in units.
            speed: Speed in units per tick (must be positive).

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("Speed must be positive.")
        return int(math.ceil(length / speed))

    def route_for(self, start: Point, stops: Sequence[Point], speed: int,
                  route_id: int) -> Route:
        """Build a Route object that visits ``stops`` in order.

        Args:
            start: Starting position of the rider.
            stops: Ordered destinations.
            speed: Rider speed in units per tick.
            route_id: Identifier stored in the route.

        Returns:
            A Route whose waypoints begin with ``start``.
        """
        waypoints = self.plan_sequence(start, stops)
        length = self.path_length(start, waypoints)
        return Route(
            route_id=route_id,
            estimated_ticks=self.estimate_ticks(length, speed),
            length=length,
            waypoints=[start] + waypoints,
        )
