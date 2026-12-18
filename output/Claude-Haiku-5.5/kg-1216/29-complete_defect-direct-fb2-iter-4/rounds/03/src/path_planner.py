"""Grid-based path planning for the food delivery simulator.

The map is an 8x8 grid of 100x100 unit cells (an 800x800 coordinate system).
Each cell has a lane-centre node at ``(i * 100 + 50, j * 100 + 50)``. Lanes
join adjacent nodes and form the street network, so every planned route is a
sequence of adjacent nodes and every leg is an axis-aligned move.

Planning rules:
    * Straight-line movement is preferred: turns carry a small penalty.
    * Special case: when the target lies directly above/below (same column) or
      left/right (same row) of the start, a straight street route is returned.
    * Nodes reserved by other riders carry a penalty so that routes avoid
      likely conflicts (path conflict and deadlock avoidance).
"""

import heapq
from typing import Iterable, List, Optional, Sequence, Tuple

Point = Tuple[int, int]


class PathPlanner:
    """Dijkstra-based planner over the street lattice.

    Attributes:
        grid_dim: Number of cells per map side (8).
        cell_size: Size of one cell in map units (100).
        turn_penalty: Extra cost applied when the route changes direction.
        reserved_penalty: Extra cost applied to nodes reserved by other riders.
    """

    DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))

    def __init__(self, grid_dim: int = 8, cell_size: int = 100,
                 turn_penalty: float = 0.5, reserved_penalty: float = 4.0) -> None:
        """Create a planner for a grid of ``grid_dim`` x ``grid_dim`` cells.

        Args:
            grid_dim: Number of cells along each axis.
            cell_size: Side length of a cell in map units.
            turn_penalty: Cost added to a turn in the route.
            reserved_penalty: Cost added to entering a reserved node.
        """
        self.grid_dim = grid_dim
        self.cell_size = cell_size
        self.turn_penalty = turn_penalty
        self.reserved_penalty = reserved_penalty
        self.half_cell = cell_size // 2

    def to_index(self, point: Point) -> Tuple[int, int]:
        """Convert a map coordinate into a grid cell index ``(i, j)``.

        Coordinates on the far edge (800) are clamped into the last cell.
        """
        i = min(max(point[0] // self.cell_size, 0), self.grid_dim - 1)
        j = min(max(point[1] // self.cell_size, 0), self.grid_dim - 1)
        return i, j

    def to_point(self, i: int, j: int) -> Point:
        """Return the lane-centre node of cell ``(i, j)``."""
        return i * self.cell_size + self.half_cell, j * self.cell_size + self.half_cell

    def is_aligned(self, start: Point, goal: Point) -> bool:
        """Return True when ``goal`` is directly above/below or beside ``start``.

        This is the "special case" of a straight vertical or horizontal move.
        """
        si, sj = self.to_index(start)
        gi, gj = self.to_index(goal)
        if (si, sj) == (gi, gj):
            return False
        return si == gi or sj == gj

    def plan(self, start: Point, goal: Point,
             reserved: Optional[Iterable[Point]] = None) -> List[Point]:
        """Plan a route from ``start`` to ``goal`` along the street lattice.

        Args:
            start: Starting lane-centre node.
            goal: Destination lane-centre node.
            reserved: Nodes currently occupied or claimed by other riders.

        Returns:
            Ordered list of nodes to visit, excluding ``start`` and including
            ``goal``. An empty list means the start and goal share a cell.
        """
        s = self.to_index(start)
        g = self.to_index(goal)
        if s == g:
            return []
        if s[0] == g[0] or s[1] == g[1]:
            return self._straight(s, g)

        reserved_idx = set()
        if reserved:
            reserved_idx = {self.to_index(p) for p in reserved}

        start_key = (s[0], s[1], -1)
        best = {start_key: 0.0}
        prev = {}
        heap = [(0.0, s[0], s[1], -1)]
        end_key = None

        while heap:
            cost, i, j, d = heapq.heappop(heap)
            key = (i, j, d)
            if cost > best.get(key, float("inf")):
                continue
            if (i, j) == g:
                end_key = key
                break
            for nd, (di, dj) in enumerate(self.DIRECTIONS):
                ni, nj = i + di, j + dj
                if not (0 <= ni < self.grid_dim and 0 <= nj < self.grid_dim):
                    continue
                step = 1.0
                if d != -1 and d != nd:
                    step += self.turn_penalty
                if (ni, nj) in reserved_idx and (ni, nj) != g:
                    step += self.reserved_penalty
                new_key = (ni, nj, nd)
                new_cost = cost + step
                if new_cost < best.get(new_key, float("inf")):
                    best[new_key] = new_cost
                    prev[new_key] = key
                    heapq.heappush(heap, (new_cost, ni, nj, nd))

        if end_key is None:
            return []

        nodes: List[Point] = []
        key = end_key
        while key != start_key:
            nodes.append(self.to_point(key[0], key[1]))
            key = prev[key]
        nodes.reverse()
        return nodes

    def _straight(self, s: Tuple[int, int], g: Tuple[int, int]) -> List[Point]:
        """Return the straight street route between two aligned cells."""
        nodes: List[Point] = []
        i, j = s
        while i != g[0]:
            i += 1 if g[0] > i else -1
            nodes.append(self.to_point(i, j))
        while j != g[1]:
            j += 1 if g[1] > j else -1
            nodes.append(self.to_point(i, j))
        return nodes

    @staticmethod
    def path_length(start: Point, nodes: Sequence[Point]) -> int:
        """Return the Manhattan length of the polyline ``start -> nodes``."""
        total = 0
        prev = start
        for node in nodes:
            total += abs(node[0] - prev[0]) + abs(node[1] - prev[1])
            prev = node
        return total
