"""Grid-based path planning for riders on the 8x8 street map.

Routes are sequences of lattice points spaced 50 units apart. Streets lie on
grid lines (x or y divisible by 100). The planner prefers street segments by
charging a higher cost for moves that leave the street network. Riders may
only step onto street points, or onto the start/goal points themselves, which
models entering and leaving a block.
"""

import heapq
import logging
from typing import Dict, List, Optional, Sequence, Tuple

import config

Point = Tuple[int, int]

logger = logging.getLogger(__name__)


def _sign(value: int) -> int:
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


class PathPlanner:
    """Plans axis-aligned routes on the street network.

    Special cases handled:
        * Target directly above/below/left/right of the start: a straight
          route is used when every intermediate point lies on a street.
        * Multi-destination routes: ``plan_sequence`` chains legs so that the
          route from restaurant to customer is continuous.
        * Off-street start or goal points (block centers) are allowed as
          endpoints only.
    """

    def __init__(self, grid_size: int = config.MAP_SIZE,
                 street_priority: bool = True) -> None:
        """Create a planner.

        Args:
            grid_size: Side length of the square map.
            street_priority: When True, off-street moves cost more than
                street moves so that streets are preferred.
        """
        self.grid_size = grid_size
        self.street_priority = street_priority
        self.step = config.LATTICE_STEP
        self.cell_size = config.CELL_SIZE

    # ------------------------------------------------------------------
    # Geometry helpers
    # ------------------------------------------------------------------
    def is_in_bounds(self, point: Point) -> bool:
        """Return True when ``point`` lies inside the map."""
        x, y = point
        return 0 <= x <= self.grid_size and 0 <= y <= self.grid_size

    def is_on_road(self, point: Point) -> bool:
        """Return True when ``point`` lies on a street (a grid line)."""
        x, y = point
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_aligned(self, start: Point, goal: Point) -> bool:
        """Return True when ``goal`` is directly above/below or beside ``start``."""
        return start[0] == goal[0] or start[1] == goal[1]

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @classmethod
    def path_length(cls, nodes: Sequence[Point]) -> int:
        """Return the total Manhattan length of a node sequence."""
        total = 0
        for prev, nxt in zip(nodes, nodes[1:]):
            total += cls.manhattan(prev, nxt)
        return total

    def road_points(self) -> List[Point]:
        """Return every lattice point that lies on a street."""
        points: List[Point] = []
        for x in range(0, self.grid_size + 1, self.step):
            for y in range(0, self.grid_size + 1, self.step):
                if self.is_on_road((x, y)):
                    points.append((x, y))
        return points

    # ------------------------------------------------------------------
    # Planning
    # ------------------------------------------------------------------
    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Plan a route from ``start`` to ``goal``.

        Args:
            start: Current lattice position.
            goal: Destination lattice position.

        Returns:
            Ordered list of points to visit after ``start``, ending with
            ``goal``. An empty list means the start already equals the goal.

        Raises:
            ValueError: If a point is out of bounds or no route exists.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if not self.is_in_bounds(start) or not self.is_in_bounds(goal):
            raise ValueError(f"Point out of bounds: start={start}, goal={goal}")
        straight = self._straight_route(start, goal)
        if straight is not None:
            return straight
        return self._dijkstra(start, goal)

    def plan_sequence(self, start: Point, destinations: Sequence[Point]) -> List[Point]:
        """Plan a continuous route through several destinations in order.

        Args:
            start: Starting lattice position.
            destinations: Ordered destinations (e.g. restaurant, then customer).

        Returns:
            Concatenated route points, excluding ``start``.
        """
        route: List[Point] = []
        current = start
        for destination in destinations:
            leg = self.plan(current, destination)
            route.extend(leg)
            current = destination
        return route

    def _straight_route(self, start: Point, goal: Point) -> Optional[List[Point]]:
        """Return a direct route when start and goal are aligned, else None."""
        if start == goal:
            return []
        if not self.is_aligned(start, goal):
            return None
        dx = goal[0] - start[0]
        dy = goal[1] - start[1]
        distance = abs(dx) + abs(dy)
        if distance % self.step != 0:
            return None
        sx, sy = _sign(dx), _sign(dy)
        steps = distance // self.step
        route: List[Point] = []
        for i in range(1, steps + 1):
            node = (start[0] + sx * self.step * i, start[1] + sy * self.step * i)
            if node != goal and not self.is_on_road(node):
                return None
            route.append(node)
        return route

    def _is_walkable(self, point: Point, start: Point, goal: Point) -> bool:
        """Return True when the rider may occupy ``point`` while routing."""
        if not self.is_in_bounds(point):
            return False
        return self.is_on_road(point) or point == start or point == goal

    def _step_cost(self, a: Point, b: Point) -> float:
        """Return the cost of moving from ``a`` to neighbour ``b``."""
        cost = float(self.step)
        if self.street_priority and not (self.is_on_road(a) and self.is_on_road(b)):
            cost *= config.OFF_ROAD_PENALTY
        return cost

    def _dijkstra(self, start: Point, goal: Point) -> List[Point]:
        """Find the cheapest street-preferring route using Dijkstra's algorithm."""
        infinity = float("inf")
        best: Dict[Point, float] = {start: 0.0}
        previous: Dict[Point, Point] = {}
        heap: List[Tuple[float, Point]] = [(0.0, start)]

        while heap:
            cost, node = heapq.heappop(heap)
            if node == goal:
                break
            if cost > best.get(node, infinity):
                continue
            for dx, dy in ((self.step, 0), (-self.step, 0),
                           (0, self.step), (0, -self.step)):
                nxt = (node[0] + dx, node[1] + dy)
                if not self._is_walkable(nxt, start, goal):
                    continue
                new_cost = cost + self._step_cost(node, nxt)
                if new_cost < best.get(nxt, infinity):
                    best[nxt] = new_cost
                    previous[nxt] = node
                    heapq.heappush(heap, (new_cost, nxt))

        if goal not in best:
            raise ValueError(f"No route from {start} to {goal}")

        route: List[Point] = []
        node = goal
        while node != start:
            route.append(node)
            node = previous[node]
        route.reverse()
        return route
