"""Grid-based path planning for the food delivery simulator.

The map is an 800x800 coordinate system divided into 8x8 cells of 100x100
units. Streets run along the grid lines (a coordinate that is a multiple of
100). Intersections are points where both coordinates are multiples of 100;
restaurants and customers are located on intersections. Riders only travel
along streets, so routes are sequences of adjacent intersections.

Conflict/deadlock handling: riders do not reserve road segments and never
block each other, so no circular waiting can occur. Every route is finite and
every rider makes progress each tick, which rules out deadlock.
"""

import heapq
import itertools
import logging
from typing import List, Optional, Tuple

MAP_SIZE = 800
GRID_STEP = 100
CELLS_PER_AXIS = MAP_SIZE // GRID_STEP          # 8 cells
INTERSECTIONS_PER_AXIS = CELLS_PER_AXIS + 1     # 9 intersections
TURN_PENALTY = 0.5
DIRECTIONS = ((1, 0), (0, 1), (-1, 0), (0, -1))

Point = Tuple[int, int]

logger = logging.getLogger(__name__)


def clamp(value: int) -> int:
    """Clamp a coordinate into the valid map range ``[0, MAP_SIZE]``.

    Args:
        value: Raw coordinate.

    Returns:
        The clamped integer coordinate.
    """
    return max(0, min(MAP_SIZE, int(value)))


def snap_to_intersection(x: int, y: int) -> Point:
    """Snap an arbitrary map coordinate to the nearest street intersection.

    Points at integer hundreds are kept as they are. Other values are rounded
    to the nearest multiple of 100 and clamped to the map bounds.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        A tuple ``(x, y)`` of intersection coordinates.
    """
    sx = clamp(((int(x) + GRID_STEP // 2) // GRID_STEP) * GRID_STEP)
    sy = clamp(((int(y) + GRID_STEP // 2) // GRID_STEP) * GRID_STEP)
    return sx, sy


def cell_center(value: int) -> int:
    """Return the center coordinate of the grid cell containing ``value``.

    Implements ``center = (value // 100) * 100 + 50`` with the cell index
    clamped to the 8x8 grid.

    Args:
        value: Coordinate along one axis.

    Returns:
        The center coordinate of the containing cell.
    """
    index = min(max(int(value) // GRID_STEP, 0), CELLS_PER_AXIS - 1)
    return index * GRID_STEP + GRID_STEP // 2


def is_road(x: int, y: int) -> bool:
    """Return True if the point lies on a street (grid line)."""
    return x % GRID_STEP == 0 or y % GRID_STEP == 0


def is_intersection(x: int, y: int) -> bool:
    """Return True if the point is a street intersection."""
    return x % GRID_STEP == 0 and y % GRID_STEP == 0


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    On a full street grid this equals the length of the shortest street route.

    Args:
        a: First point.
        b: Second point.

    Returns:
        Manhattan distance in map units.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class PathPlanner:
    """Plans street-following routes with a preference for straight lines.

    The planner runs Dijkstra's algorithm over (intersection, heading) states.
    Each block costs 1 and each right-angle turn adds ``turn_penalty``, so the
    resulting route prefers long straight segments.
    """

    def __init__(self, turn_penalty: float = TURN_PENALTY) -> None:
        """Create a planner.

        Args:
            turn_penalty: Extra cost added for each change of direction.
        """
        self.turn_penalty = turn_penalty

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Compute a street route from ``start`` to ``goal``.

        Args:
            start: Starting intersection.
            goal: Destination intersection.

        Returns:
            The ordered list of intersections to visit, excluding ``start`` and
            ending with ``goal``. Returns an empty list if the start equals the
            goal or the goal is unreachable.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []

        counter = itertools.count()
        heap = [(0.0, next(counter), start, None)]
        dist = {(start, None): 0.0}
        prev = {}

        while heap:
            cost, _, node, heading = heapq.heappop(heap)
            if node == goal:
                return self._reconstruct(prev, (node, heading))
            if cost > dist.get((node, heading), float("inf")):
                continue
            for direction in DIRECTIONS:
                nxt = (node[0] + direction[0] * GRID_STEP,
                       node[1] + direction[1] * GRID_STEP)
                if not (0 <= nxt[0] <= MAP_SIZE and 0 <= nxt[1] <= MAP_SIZE):
                    continue
                step_cost = 1.0
                if heading is not None and heading != direction:
                    step_cost += self.turn_penalty
                new_cost = cost + step_cost
                key = (nxt, direction)
                if new_cost < dist.get(key, float("inf")):
                    dist[key] = new_cost
                    prev[key] = (node, heading)
                    heapq.heappush(heap, (new_cost, next(counter), nxt, direction))

        logger.warning("No route found from %s to %s", start, goal)
        return []

    @staticmethod
    def _reconstruct(prev: dict, key: tuple) -> List[Point]:
        """Rebuild the node sequence from the predecessor map.

        Args:
            prev: Predecessor mapping of search states.
            key: Final state reached at the goal.

        Returns:
            Nodes in travel order, excluding the start node.
        """
        nodes = []
        while key in prev:
            nodes.append(key[0])
            key = prev[key]
        nodes.reverse()
        return nodes

    @staticmethod
    def route_length(points: List[Point]) -> int:
        """Return the total street length of a polyline of intersections.

        Args:
            points: Ordered list of points.

        Returns:
            Sum of Manhattan distances between consecutive points.
        """
        return sum(manhattan(points[i], points[i + 1])
                   for i in range(len(points) - 1))


def nearest_point(points: List[Point], target: Point) -> Optional[Point]:
    """Return the point in ``points`` closest to ``target`` (Manhattan)."""
    if not points:
        return None
    return min(points, key=lambda p: (manhattan(p, target), p))
