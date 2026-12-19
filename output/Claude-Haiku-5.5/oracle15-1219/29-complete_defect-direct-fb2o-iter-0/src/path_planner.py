"""Grid-based path planning on the 800x800 map.

The map is an 8x8 grid of 100x100 cells. Streets lie on lines where the x or
y coordinate is a multiple of 100. Movement happens on a lattice with a step
of 50 units, so cell centres (x % 100 == 50) and street intersections are
both lattice nodes. Travelling along a street is cheaper than cutting through
a block, which gives street-first routes. Occupied nodes receive a penalty so
riders avoid each other when an alternative exists.
"""

import heapq
import itertools
import logging
from typing import Dict, Iterable, Iterator, List, Optional, Sequence, Set, Tuple

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
LATTICE_STEP = 50
STREET_COST = 1
BLOCK_COST = 3
OCCUPIED_PENALTY = 6

Point = Tuple[int, int]


class PathPlanner:
    """Dijkstra-based planner over the street lattice."""

    def __init__(self, map_size: int = MAP_SIZE, step: int = LATTICE_STEP) -> None:
        """Create a planner.

        Args:
            map_size: Side length of the square map in units.
            step: Lattice step in units. Must divide ``map_size``.

        Raises:
            ValueError: If ``step`` does not divide ``map_size``.
        """
        if step <= 0 or map_size % step:
            raise ValueError("step must be a positive divisor of map_size")
        self.map_size = map_size
        self.step = step

    def snap(self, point: Sequence[int]) -> Point:
        """Clamp a point to the map and snap it to the lattice.

        Args:
            point: ``(x, y)`` pair.

        Returns:
            The nearest lattice point inside the map.
        """
        x = min(self.map_size, max(0, int(round(point[0] / self.step)) * self.step))
        y = min(self.map_size, max(0, int(round(point[1] / self.step)) * self.step))
        return (x, y)

    @staticmethod
    def is_street(point: Sequence[int]) -> bool:
        """Return True if the point lies on a street grid line."""
        return point[0] % CELL_SIZE == 0 or point[1] % CELL_SIZE == 0

    @staticmethod
    def alignment(a: Sequence[int], b: Sequence[int]) -> Optional[str]:
        """Describe whether two points are directly above/below or left/right.

        Returns:
            ``"vertical"`` if they share an x coordinate, ``"horizontal"`` if
            they share a y coordinate, otherwise ``None``.
        """
        if a[0] == b[0] and a[1] != b[1]:
            return "vertical"
        if a[1] == b[1] and a[0] != b[0]:
            return "horizontal"
        return None

    @staticmethod
    def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def neighbors(self, point: Point) -> Iterator[Point]:
        """Yield lattice neighbours of ``point`` that lie inside the map."""
        x, y = point
        s = self.step
        m = self.map_size
        for nx, ny in ((x + s, y), (x - s, y), (x, y + s), (x, y - s)):
            if 0 <= nx <= m and 0 <= ny <= m:
                yield (nx, ny)

    def edge_cost(self, a: Point, b: Point) -> int:
        """Return the cost of one lattice step from ``a`` to ``b``.

        A step along a street line costs ``STREET_COST``; a step that cuts
        through a block costs ``BLOCK_COST``.
        """
        if a[1] == b[1]:  # horizontal movement along row y
            return STREET_COST if a[1] % CELL_SIZE == 0 else BLOCK_COST
        return STREET_COST if a[0] % CELL_SIZE == 0 else BLOCK_COST

    def plan(
        self,
        start: Sequence[int],
        goal: Sequence[int],
        blocked: Optional[Iterable[Point]] = None,
    ) -> List[Point]:
        """Compute a street-preferring path from ``start`` to ``goal``.

        Args:
            start: Starting ``(x, y)``.
            goal: Target ``(x, y)``.
            blocked: Nodes occupied by other riders; they are penalised.

        Returns:
            List of lattice points from the first step to ``goal`` inclusive.
            Empty if already at the goal or no path exists.
        """
        start_node = self.snap(start)
        goal_node = self.snap(goal)
        if start_node == goal_node:
            return []
        blocked_set: Set[Point] = set(blocked) if blocked else set()

        dist: Dict[Point, int] = {start_node: 0}
        prev: Dict[Point, Point] = {}
        heap: List[Tuple[int, Point]] = [(0, start_node)]
        while heap:
            cost, node = heapq.heappop(heap)
            if node == goal_node:
                break
            if cost > dist[node]:
                continue
            for nb in self.neighbors(node):
                step_cost = self.edge_cost(node, nb)
                if nb in blocked_set and nb != goal_node:
                    step_cost += OCCUPIED_PENALTY
                new_cost = cost + step_cost
                if new_cost < dist.get(nb, float("inf")):
                    dist[nb] = new_cost
                    prev[nb] = node
                    heapq.heappush(heap, (new_cost, nb))

        if goal_node not in prev:
            logger.debug("no path from %s to %s", start_node, goal_node)
            return []
        path: List[Point] = []
        node = goal_node
        while node != start_node:
            path.append(node)
            node = prev[node]
        path.reverse()
        return path

    def plan_sequence(
        self,
        start: Sequence[int],
        stops: Sequence[Sequence[int]],
        blocked: Optional[Iterable[Point]] = None,
    ) -> List[Point]:
        """Plan a continuous path visiting several stops.

        For up to six stops the visiting order with the lowest total Manhattan
        length is chosen; otherwise the given order is used.

        Returns:
            Concatenated list of lattice points for all legs.
        """
        stop_list = [self.snap(s) for s in stops]
        if 1 < len(stop_list) <= 6:
            best_order = min(
                itertools.permutations(stop_list),
                key=lambda order: self._chain_length(start, order),
            )
            stop_list = list(best_order)
        blocked_list = list(blocked) if blocked else None
        path: List[Point] = []
        current = self.snap(start)
        for stop in stop_list:
            path.extend(self.plan(current, stop, blocked_list))
            current = stop
        return path

    def _chain_length(self, start: Sequence[int], stops: Sequence[Point]) -> int:
        """Total Manhattan length of visiting ``stops`` in order from ``start``."""
        total = 0
        current = start
        for stop in stops:
            total += self.manhattan(current, stop)
            current = stop
        return total
