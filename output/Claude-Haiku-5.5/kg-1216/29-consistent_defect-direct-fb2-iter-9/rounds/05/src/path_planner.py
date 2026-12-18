"""Grid-based path planning along the street network.

Streets are the grid lines of the 8x8 cell map: every point whose x or y
coordinate is a multiple of ``CELL_SIZE`` lies on a road. Restaurants and
customers sit on intersections (both coordinates are multiples of
``CELL_SIZE``). Routes are axis-aligned and consist of right-angle turns and
straight segments only. A rider that starts off the streets (for example at
a cell center) first steps to the nearest street.
"""

import logging
import math
from typing import Iterable, List, Optional, Sequence, Tuple

import constants as c

logger = logging.getLogger(__name__)

Point = Tuple[int, int]


class PathPlanner:
    """Pathfinding logic for riders on the street grid.

    All methods are stateless; the class groups related helpers together.
    """

    # Geometry helpers -----------------------------------------------------
    @staticmethod
    def in_bounds(point: Point) -> bool:
        """Return True if ``point`` lies inside the 0-800 map."""
        x, y = point
        return 0 <= x <= c.MAP_SIZE and 0 <= y <= c.MAP_SIZE

    @classmethod
    def is_on_road(cls, point: Point) -> bool:
        """Return True if ``point`` lies on a street (grid line)."""
        x, y = point
        return cls.in_bounds(point) and (
            x % c.CELL_SIZE == 0 or y % c.CELL_SIZE == 0
        )

    @staticmethod
    def is_intersection(point: Point) -> bool:
        """Return True if both coordinates are multiples of the cell size."""
        x, y = point
        return x % c.CELL_SIZE == 0 and y % c.CELL_SIZE == 0

    @classmethod
    def snap_to_road(cls, point: Point) -> Point:
        """Move an off-road point to the nearest horizontal street.

        Only the y coordinate changes, so the rider steps perpendicular to
        the nearest street.
        """
        if cls.is_on_road(point):
            return point
        x, y = point
        snapped_y = min(int(y / c.CELL_SIZE + 0.5) * c.CELL_SIZE, c.MAP_SIZE)
        return (x, snapped_y)

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def euclidean(a: Point, b: Point) -> float:
        """Return the Euclidean distance: sqrt((ax-bx)^2 + (ay-by)^2)."""
        return math.hypot(a[0] - b[0], a[1] - b[1])

    @staticmethod
    def is_special_case(start: Point, target: Point) -> bool:
        """Return True when start and target are directly above/below
        (same x) or directly left/right (same y) of each other.

        Such targets are reached with a single straight movement.
        """
        return start[0] == target[0] or start[1] == target[1]

    # Route construction ---------------------------------------------------
    @classmethod
    def _route_on_road(cls, start: Point, route: Sequence[Point]) -> bool:
        """Check that every segment of ``route`` runs along a street."""
        prev = start
        for point in route:
            if not cls.in_bounds(point):
                return False
            if point == prev:
                continue
            if point[1] == prev[1] and point[1] % c.CELL_SIZE == 0:
                prev = point
                continue
            if point[0] == prev[0] and point[0] % c.CELL_SIZE == 0:
                prev = point
                continue
            return False
        return True

    @classmethod
    def candidate_routes(cls, start: Point, target: Point) -> List[List[Point]]:
        """Return all valid street-following routes from a road start to target.

        Candidates are:
          * the direct straight segment (special case: same row or column);
          * the L-shaped route moving horizontally first;
          * the L-shaped route moving vertically first.

        Only candidates whose segments lie on streets are returned.
        """
        if start == target:
            return []
        sx, sy = start
        tx, ty = target
        options: List[List[Point]] = []
        if sx == tx or sy == ty:
            options.append([(tx, ty)])
        options.append([(tx, sy), (tx, ty)])   # horizontal first
        options.append([(sx, ty), (tx, ty)])   # vertical first

        routes: List[List[Point]] = []
        for option in options:
            if option in routes:
                continue
            if cls._route_on_road(start, option):
                routes.append(option)
        return routes

    @classmethod
    def plan(
        cls,
        start: Point,
        target: Point,
        occupied: Optional[Iterable[Point]] = None,
    ) -> List[Point]:
        """Compute the list of waypoints from ``start`` to ``target``.

        If ``start`` is off the streets (e.g. a cell center), the first
        waypoint is the nearest street point, followed by the normal route.

        Conflict avoidance: when several routes are possible, the route whose
        corner waypoint is currently occupied by the fewest other riders is
        selected. Riders never block each other, so no deadlock can occur.

        Args:
            start: Current position of the rider.
            target: Destination (restaurant or customer intersection).
            occupied: Positions of other riders.

        Returns:
            Ordered list of waypoints (excluding ``start``). Empty if already
            at the target.

        Raises:
            ValueError: If no street-following route exists.
        """
        if start == target:
            return []
        if not cls.is_on_road(start):
            snapped = cls.snap_to_road(start)
            if snapped == target:
                return [snapped]
            return [snapped] + cls.plan(snapped, target, occupied)

        routes = cls.candidate_routes(start, target)
        if not routes:
            raise ValueError(f"No street route from {start} to {target}")
        if occupied is None or len(routes) == 1:
            return list(routes[0])
        taken = set(occupied)
        best = min(
            range(len(routes)),
            key=lambda i: (sum(1 for p in routes[i] if p in taken), i),
        )
        if best != 0:
            logger.debug("Route %s chosen to avoid occupied corner", routes[best])
        return list(routes[best])

    @classmethod
    def full_route(
        cls,
        start: Point,
        pickup: Point,
        dropoff: Point,
        occupied: Optional[Iterable[Point]] = None,
    ) -> List[Point]:
        """Return the continuous route start -> pickup -> dropoff.

        The returned list includes ``start`` as its first element.
        """
        points: List[Point] = [start]
        current = start
        for leg in (pickup, dropoff):
            points.extend(cls.plan(current, leg, occupied))
            current = leg
        return points

    @classmethod
    def route_length(cls, points: Sequence[Point]) -> int:
        """Return the total travelled length along a polyline of waypoints."""
        return sum(
            cls.manhattan(points[i], points[i + 1])
            for i in range(len(points) - 1)
        )
