"""Grid-based path planning on the 800x800 street map.

The routing lattice has points every 50 units. Points where x or y is a
multiple of 100 lie on streets. Points where both coordinates are 50 modulo
100 are cell centres (restaurant / customer locations). A cell centre connects
only to its four edge midpoints, which are always on streets. Street edges are
cheaper than access edges, so routes prefer driving along streets.
"""

import heapq
import logging
from typing import Iterator, List, Sequence, Tuple

try:
    from .config import (
        MAP_SIZE,
        CELL_SIZE,
        CELL_HALF,
        LATTICE_STEP,
        ROAD_STEP_COST,
        ACCESS_STEP_COST,
    )
except ImportError:  # pragma: no cover - executed when run as top-level module
    from config import (
        MAP_SIZE,
        CELL_SIZE,
        CELL_HALF,
        LATTICE_STEP,
        ROAD_STEP_COST,
        ACCESS_STEP_COST,
    )

logger = logging.getLogger(__name__)

Point = Tuple[int, int]


def is_valid_point(point: Point) -> bool:
    """Return True if the point lies inside the 800x800 map."""
    x, y = point
    return 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE


def is_cell_center(point: Point) -> bool:
    """Return True if the point is a grid cell centre (restaurant/customer site)."""
    return point[0] % CELL_SIZE == CELL_HALF and point[1] % CELL_SIZE == CELL_HALF


def snap_to_lattice(point: Point) -> Point:
    """Snap a point down to the routing lattice (multiples of 50).

    Args:
        point: Any point inside the map.

    Returns:
        The lattice point at or below-left of ``point``.
    """
    x = max(0, min(int(point[0]), MAP_SIZE))
    y = max(0, min(int(point[1]), MAP_SIZE))
    return (x // LATTICE_STEP * LATTICE_STEP, y // LATTICE_STEP * LATTICE_STEP)


class PathPlanner:
    """Computes street-preferring routes between map points.

    The planner is stateless apart from its helper methods, so a single
    instance may be shared by riders, order management and display code.
    """

    def neighbors(self, point: Point) -> Iterator[Tuple[Point, int]]:
        """Yield the walkable neighbours of a lattice point with step costs.

        Args:
            point: A lattice point.

        Yields:
            Tuples of ``(neighbour_point, step_cost)``.
        """
        x, y = point
        for dx, dy in (
            (LATTICE_STEP, 0),
            (-LATTICE_STEP, 0),
            (0, LATTICE_STEP),
            (0, -LATTICE_STEP),
        ):
            nxt = (x + dx, y + dy)
            if not is_valid_point(nxt):
                continue
            if dy == 0:
                on_street = y % CELL_SIZE == 0
            else:
                on_street = x % CELL_SIZE == 0
            if on_street:
                yield nxt, ROAD_STEP_COST
            elif is_cell_center(point) or is_cell_center(nxt):
                yield nxt, ACCESS_STEP_COST

    def plan(self, start: Sequence[int], goal: Sequence[int]) -> List[Point]:
        """Compute the cheapest street-preferring path from start to goal.

        Start points that are not on the lattice (a rider in the middle of an
        edge) are snapped down to the lattice first.

        Args:
            start: Starting point ``(x, y)``.
            goal: Destination point ``(x, y)``.

        Returns:
            Waypoints after ``start`` up to and including ``goal``. An empty
            list is returned if start and goal coincide.

        Raises:
            ValueError: If the goal is outside the map or the goal is unreachable.
        """
        start_pt = snap_to_lattice((int(start[0]), int(start[1])))
        goal_pt = (int(goal[0]), int(goal[1]))
        if not is_valid_point(goal_pt):
            raise ValueError(f"goal {goal_pt} is outside the map")
        if goal_pt[0] % LATTICE_STEP or goal_pt[1] % LATTICE_STEP:
            raise ValueError(f"goal {goal_pt} is not on the routing lattice")
        if start_pt == goal_pt:
            return []

        best = {start_pt: 0}
        prev = {}
        heap = [(0, start_pt)]
        while heap:
            cost, node = heapq.heappop(heap)
            if node == goal_pt:
                break
            if cost > best.get(node, float("inf")):
                continue
            for nxt, step in self.neighbors(node):
                new_cost = cost + step
                if new_cost < best.get(nxt, float("inf")):
                    best[nxt] = new_cost
                    prev[nxt] = node
                    heapq.heappush(heap, (new_cost, nxt))

        if goal_pt not in best:
            raise ValueError(f"goal {goal_pt} is unreachable from {start_pt}")

        path: List[Point] = []
        node = goal_pt
        while node != start_pt:
            path.append(node)
            node = prev[node]
        path.reverse()
        return path

    def plan_multi(self, start: Sequence[int], goals: Sequence[Sequence[int]]) -> List[Point]:
        """Plan a continuous route through several destinations in order.

        Args:
            start: Starting point.
            goals: Ordered destinations (e.g. restaurant, then customer).

        Returns:
            Concatenated waypoints excluding ``start``.
        """
        current = (int(start[0]), int(start[1]))
        route: List[Point] = []
        for goal in goals:
            segment = self.plan(current, goal)
            route.extend(segment)
            current = (int(goal[0]), int(goal[1]))
        return route

    @staticmethod
    def path_length(start: Sequence[int], path: Sequence[Sequence[int]]) -> int:
        """Return the total axis-aligned length of a waypoint sequence.

        Args:
            start: Starting point of the path.
            path: Waypoints after ``start``.

        Returns:
            Total Manhattan length in map units.
        """
        total = 0
        prev_x, prev_y = int(start[0]), int(start[1])
        for point in path:
            px, py = int(point[0]), int(point[1])
            total += abs(px - prev_x) + abs(py - prev_y)
            prev_x, prev_y = px, py
        return total

    def distance(self, start: Sequence[int], goal: Sequence[int]) -> int:
        """Return the street-route distance between two points.

        Args:
            start: Starting point.
            goal: Destination point.

        Returns:
            Route length in map units.
        """
        return self.path_length(start, self.plan(start, goal))
