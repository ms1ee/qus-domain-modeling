"""Grid-based path planning for the 800x800 dispatch map.

Map layout:
    * The map is an 8x8 grid of 100x100 cells.
    * Street lines are the grid lines: points where x % 100 == 0 or
      y % 100 == 0.
    * Restaurant and customer locations are cell centres, where both
      coordinates satisfy x % 100 == 50 and y % 100 == 50. A cell centre is
      connected to the street by a 50-unit spur to each adjacent street point.

Planning works on a lattice with a 50-unit step. The planner uses Dijkstra
search with a small turn penalty, so it prefers straight segments and
right-angle turns along streets. Riders may only stand on street points, on
their own start point, or on their own goal point.
"""

import heapq
import math
from typing import Dict, List, Tuple

Point = Tuple[int, int]

GRID_SIZE = 800
CELL_SIZE = 100
STREET_STEP = 50
HOP_COST = 10
TURN_PENALTY = 1
_NO_DIR = -1
DIRECTIONS = (
    (STREET_STEP, 0),
    (-STREET_STEP, 0),
    (0, STREET_STEP),
    (0, -STREET_STEP),
)


def in_bounds(x: int, y: int) -> bool:
    """Return True when the point lies inside the 0-800 map."""
    return 0 <= x <= GRID_SIZE and 0 <= y <= GRID_SIZE


def is_street(x: int, y: int) -> bool:
    """Return True when the point lies on a street (grid line)."""
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def is_cell_center(x: int, y: int) -> bool:
    """Return True when the point is a restaurant/customer cell centre."""
    half = CELL_SIZE // 2
    return x % CELL_SIZE == half and y % CELL_SIZE == half


def snap_to_lattice(x: int, y: int) -> Point:
    """Round a point down to the 50-unit planning lattice.

    A rider in the middle of a street hop is snapped to the node it has
    most recently passed. Points already on the lattice are unchanged.
    """
    return (
        (int(x) // STREET_STEP) * STREET_STEP,
        (int(y) // STREET_STEP) * STREET_STEP,
    )


class PathPlanner:
    """Plans routes along streets between lattice points.

    Movement rules:
        * Only axis-aligned moves of one lattice step are allowed.
        * Street points are always walkable.
        * The start and goal points are always walkable, so cell centres
          can be used as endpoints.
        * Turns cost slightly more than straight moves, so a rider heading
          directly above or below its target takes the straight street.
    """

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Compute the shortest street route from ``start`` to ``goal``.

        Args:
            start: Lattice point where the route begins.
            goal: Lattice point where the route ends.

        Returns:
            A list of lattice points, excluding ``start`` and ending with
            ``goal``. An empty list means the rider is already at the goal.

        Raises:
            ValueError: If a point is out of bounds or off the lattice.
            RuntimeError: If no route exists (should not happen on this map).
        """
        self._validate_node(start)
        self._validate_node(goal)
        if start == goal:
            return []

        best: Dict[Tuple[Point, int], float] = {(start, _NO_DIR): 0}
        parent: Dict[Tuple[Point, int], Tuple[Point, int]] = {}
        heap: List[Tuple[float, Point, int]] = [(0, start, _NO_DIR)]

        while heap:
            cost, node, direction = heapq.heappop(heap)
            if cost > best.get((node, direction), math.inf):
                continue
            if node == goal:
                return self._reconstruct(parent, (node, direction), start)
            for dir_index, (dx, dy) in enumerate(DIRECTIONS):
                nxt = (node[0] + dx, node[1] + dy)
                if not in_bounds(nxt[0], nxt[1]):
                    continue
                if not self.is_walkable(nxt, start, goal):
                    continue
                step_cost = HOP_COST
                if direction != _NO_DIR and direction != dir_index:
                    step_cost += TURN_PENALTY
                new_cost = cost + step_cost
                key = (nxt, dir_index)
                if new_cost < best.get(key, math.inf):
                    best[key] = new_cost
                    parent[key] = (node, direction)
                    heapq.heappush(heap, (new_cost, nxt, dir_index))
        raise RuntimeError(f"no route from {start} to {goal}")

    @staticmethod
    def is_walkable(node: Point, start: Point, goal: Point) -> bool:
        """Return True when a rider may stand on ``node`` during a route."""
        return is_street(node[0], node[1]) or node == start or node == goal

    @staticmethod
    def path_length(start: Point, path: List[Point]) -> int:
        """Return the total Manhattan length of a route starting at ``start``."""
        total = 0
        current = start
        for point in path:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = point
        return total

    @staticmethod
    def _reconstruct(
        parent: Dict[Tuple[Point, int], Tuple[Point, int]],
        state: Tuple[Point, int],
        start: Point,
    ) -> List[Point]:
        """Rebuild the route from the parent map."""
        path: List[Point] = []
        current = state
        origin = (start, _NO_DIR)
        while current != origin:
            path.append(current[0])
            current = parent[current]
        path.reverse()
        return path

    @staticmethod
    def _validate_node(point: Point) -> None:
        """Raise ValueError when a point is out of bounds or off the lattice."""
        x, y = point
        if not in_bounds(x, y):
            raise ValueError(f"point {point} is outside the map")
        if x % STREET_STEP or y % STREET_STEP:
            raise ValueError(f"point {point} is not on the planning lattice")
