"""Grid-based path planning along streets.

The planner works on a lattice with 50-unit spacing (17x17 nodes). Lattice
edges lying on a street line (x or y is a multiple of 100) are preferred and
cost 50. Block centres (the pickup and drop-off points) may only be entered
as the goal of a route or left as the start of a route, via "spoke" edges
that cost 60. Because block interiors cannot be used as transit, routes
always follow streets except for the last mile into a block.
"""

import heapq
import logging
from typing import Iterator, List, Optional, Sequence, Tuple

from grid import (CELL_SIZE, GRID_ROWS, MAP_SIZE, NODE_STEP, is_block_center,
                  manhattan)

Point = Tuple[int, int]

STREET_COST = 50
SPOKE_COST = 60

logger = logging.getLogger(__name__)


class PathPlanner:
    """Computes street-first routes between two map points."""

    def __init__(self, grid_size: int = GRID_ROWS) -> None:
        """Create a planner.

        Args:
            grid_size: Number of grid cells per side (8 for the 8x8 map).
        """
        self.grid_size = grid_size

    @staticmethod
    def is_aligned(a: Point, b: Point) -> bool:
        """Return True if ``b`` is directly above/below or beside ``a``."""
        return a[0] == b[0] or a[1] == b[1]

    def is_special_case(self, current: Point, target: Point) -> bool:
        """Return True when movement needs special handling.

        Special cases are: the target is directly above or below (or beside)
        the current position, or the current position is inside a block.
        """
        return (self.is_aligned(current, target)
                or is_block_center(current[0], current[1]))

    @staticmethod
    def _edge_cost(a: Point, b: Point) -> Optional[int]:
        """Return the traversal cost of edge ``a``-``b`` or None if illegal."""
        if a[1] == b[1]:
            on_street = a[1] % CELL_SIZE == 0
        else:
            on_street = a[0] % CELL_SIZE == 0
        if on_street:
            return STREET_COST
        if is_block_center(a[0], a[1]) or is_block_center(b[0], b[1]):
            return SPOKE_COST
        return None

    def _neighbors(self, node: Point, goal: Point) -> Iterator[Tuple[Point, int]]:
        """Yield legal neighbours of ``node`` with their edge costs."""
        x, y = node
        for nx, ny in ((x + NODE_STEP, y), (x - NODE_STEP, y),
                       (x, y + NODE_STEP), (x, y - NODE_STEP)):
            if not (0 <= nx <= MAP_SIZE and 0 <= ny <= MAP_SIZE):
                continue
            nxt = (nx, ny)
            # Block interiors are only allowed as the destination.
            if is_block_center(nx, ny) and nxt != goal:
                continue
            cost = self._edge_cost(node, nxt)
            if cost is not None:
                yield nxt, cost

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Compute the street-first route from ``start`` to ``goal``.

        Args:
            start: Current position (map units).
            goal: Destination (map units), typically a cell centre.

        Returns:
            Ordered list of waypoints after ``start`` ending at ``goal``.
            Empty if the two points coincide.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []

        best = {start: 0}
        previous = {}
        heap = [(0, start)]
        while heap:
            cost, node = heapq.heappop(heap)
            if node == goal:
                break
            if cost > best.get(node, float("inf")):
                continue
            for nxt, step in self._neighbors(node, goal):
                new_cost = cost + step
                if new_cost < best.get(nxt, float("inf")):
                    best[nxt] = new_cost
                    previous[nxt] = node
                    heapq.heappush(heap, (new_cost, nxt))

        if goal not in best:
            logger.warning("No grid route %s -> %s; using L-shaped fallback",
                           start, goal)
            return self._fallback(start, goal)

        path: List[Point] = []
        node = goal
        while node != start:
            path.append(node)
            node = previous[node]
        path.reverse()
        return path

    @staticmethod
    def _fallback(start: Point, goal: Point) -> List[Point]:
        """Return a simple L-shaped route used only if planning fails."""
        corner = (goal[0], start[1])
        points: List[Point] = []
        if corner not in (start, goal):
            points.append(corner)
        points.append(goal)
        return points

    @staticmethod
    def route_length(start: Point, points: Sequence[Point]) -> float:
        """Return the total travelled distance along ``points`` from ``start``."""
        total = 0.0
        prev = start
        for point in points:
            total += manhattan(prev, point)
            prev = point
        return total
