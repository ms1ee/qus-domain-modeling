"""Grid-based path planning on the street network.

Streets are the grid lines where x or y is a multiple of 100. Locations
(restaurants, customers) are intersections. Routes are axis-aligned
polylines that prefer straight streets (turns are penalised) and avoid
intersections currently occupied by other riders when possible.
"""

import heapq
import itertools
import logging
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from geometry import (
    CELL_SIZE,
    MAP_SIZE,
    Point,
    is_intersection,
    is_on_street,
    manhattan,
)

logger = logging.getLogger("dispatch.path")

DIRECTIONS: List[Tuple[int, int]] = [(1, 0), (0, 1), (-1, 0), (0, -1)]
NO_DIR = -1


class PathPlanner:
    """Plans and walks routes on the street grid.

    Class attributes:
        TURN_PENALTY: Extra cost for changing direction at an intersection.
        CONGESTION_PENALTY: Extra cost for entering an occupied intersection.
    """

    TURN_PENALTY = 30
    CONGESTION_PENALTY = 15

    @staticmethod
    def snap_to_road(point: Point) -> Point:
        """Move an off-street point onto the nearest street.

        Args:
            point: Any integer point within the map.

        Returns:
            A point lying on a street.
        """
        if is_on_street(point):
            return point
        x, y = point
        sx = max(0, min(MAP_SIZE, ((x + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE))
        sy = max(0, min(MAP_SIZE, ((y + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE))
        if abs(x - sx) <= abs(y - sy):
            return (sx, y)
        return (x, sy)

    @staticmethod
    def entry_candidates(point: Point) -> List[Tuple[Point, int]]:
        """Return the intersections reachable from a street point.

        Args:
            point: A point lying on a street.

        Returns:
            List of (intersection, distance) tuples.
        """
        x, y = point
        if is_intersection(point):
            return [(point, 0)]
        if x % CELL_SIZE == 0:
            low = (y // CELL_SIZE) * CELL_SIZE
            nodes = [(x, low), (x, low + CELL_SIZE)]
        else:
            low = (x // CELL_SIZE) * CELL_SIZE
            nodes = [(low, y), (low + CELL_SIZE, y)]
        result = []
        for node in nodes:
            if 0 <= node[0] <= MAP_SIZE and 0 <= node[1] <= MAP_SIZE:
                result.append((node, manhattan(point, node)))
        return result

    @staticmethod
    def is_straight(a: Point, b: Point) -> bool:
        """Return True if both points share a street line (direct move).

        This covers the special case where the target is directly above or
        below (or left/right of) the current position on the same street.
        """
        if a[0] == b[0] and a[0] % CELL_SIZE == 0:
            return True
        return a[1] == b[1] and a[1] % CELL_SIZE == 0

    def plan(
        self,
        start: Point,
        goal: Point,
        occupied: Optional[Iterable[Point]] = None,
    ) -> List[Point]:
        """Compute a street-following polyline from ``start`` to ``goal``.

        Args:
            start: Current position.
            goal: Destination position.
            occupied: Intersections currently occupied by other riders.

        Returns:
            Ordered waypoints beginning with ``start`` and ending with ``goal``.
        """
        occupied_set = set(occupied or [])
        start = self.snap_to_road(start)
        goal = self.snap_to_road(goal)
        if start == goal:
            return [start]
        if self.is_straight(start, goal):
            return [start, goal]

        exits: Dict[Point, int] = dict(self.entry_candidates(goal))
        entries = self.entry_candidates(start)
        no_dir = NO_DIR
        counter = itertools.count()
        heap: List[Tuple[int, int, Tuple[Point, int]]] = []
        dist: Dict[Tuple[Point, int], int] = {}
        parent: Dict[Tuple[Point, int], Optional[Tuple[Point, int]]] = {}

        for node, cost in entries:
            key = (node, no_dir)
            if cost < dist.get(key, float("inf")):
                dist[key] = cost
                parent[key] = None
                heapq.heappush(heap, (cost, next(counter), key))

        best_cost = float("inf")
        best_key: Optional[Tuple[Point, int]] = None
        while heap:
            cost, _, key = heapq.heappop(heap)
            if cost > dist.get(key, float("inf")):
                continue
            if cost >= best_cost:
                break
            node, prev_dir = key
            if node in exits:
                total = cost + exits[node]
                if total < best_cost:
                    best_cost = total
                    best_key = key
            for direction, (dx, dy) in enumerate(DIRECTIONS):
                nx = node[0] + dx * CELL_SIZE
                ny = node[1] + dy * CELL_SIZE
                if not (0 <= nx <= MAP_SIZE and 0 <= ny <= MAP_SIZE):
                    continue
                step = CELL_SIZE
                if prev_dir != no_dir and direction != prev_dir:
                    step += self.TURN_PENALTY
                if (nx, ny) in occupied_set:
                    step += self.CONGESTION_PENALTY
                next_key = ((nx, ny), direction)
                next_cost = cost + step
                if next_cost < dist.get(next_key, float("inf")):
                    dist[next_key] = next_cost
                    parent[next_key] = key
                    heapq.heappush(heap, (next_cost, next(counter), next_key))

        if best_key is None:
            logger.warning("No route found from %s to %s", start, goal)
            return [start, goal]

        nodes: List[Point] = []
        key: Optional[Tuple[Point, int]] = best_key
        while key is not None:
            nodes.append(key[0])
            key = parent[key]
        nodes.reverse()

        path = [start]
        for node in nodes + [goal]:
            if node != path[-1]:
                path.append(node)
        return path

    def route_length(self, start: Point, goal: Point) -> int:
        """Return the street distance of the planned route."""
        return self.path_length(self.plan(start, goal))

    @staticmethod
    def path_length(points: Sequence[Point]) -> int:
        """Return the total Manhattan length of a polyline."""
        total = 0
        for a, b in zip(points, points[1:]):
            total += manhattan(a, b)
        return total

    @staticmethod
    def walk(
        position: Point,
        waypoints: Sequence[Point],
        distance: int,
    ) -> Tuple[Point, List[Point], int]:
        """Advance along a polyline by up to ``distance`` units.

        Args:
            position: Current position.
            waypoints: Remaining waypoints (the next one is the first item).
            distance: Movement budget for this tick.

        Returns:
            (new_position, remaining_waypoints, distance_moved)
        """
        x, y = position
        path = list(waypoints)
        budget = distance
        moved = 0
        while budget > 0 and path:
            tx, ty = path[0]
            remaining = abs(tx - x) + abs(ty - y)
            if remaining <= budget:
                x, y = tx, ty
                budget -= remaining
                moved += remaining
                path.pop(0)
            else:
                if tx != x:
                    x += budget if tx > x else -budget
                else:
                    y += budget if ty > y else -budget
                moved += budget
                budget = 0
        return (x, y), path, moved
