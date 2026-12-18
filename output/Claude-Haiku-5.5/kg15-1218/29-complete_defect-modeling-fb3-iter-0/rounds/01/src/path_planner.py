"""Grid-based path planning for the 8x8 street map.

Riders move on an integer lattice whose spacing is ``lattice_step`` (50 by
default). Lattice points lying on a street (x or y is a multiple of the cell
size) are cheaper to traverse than points in the interior of a block, so the
planner prefers streets. Targets that share a row or column with the start
are reached with a straight line (the "directly above/below" special case).
"""

import heapq
from typing import Dict, List, Sequence, Tuple

from globalvar import get_config

Point = Tuple[int, int]


class PathPlanner:
    """Compute street-preferring routes between two map points.

    Attributes:
        map_size: Side length of the square map in units.
        cell_size: Side length of one grid cell in units.
        step: Lattice spacing used for routing.
        grid_size: Number of grid cells per side.
        off_street_pct: Cost percentage applied to off-street edges.
    """

    def __init__(self) -> None:
        """Create a planner using the current global configuration."""
        self.map_size = int(get_config("map_size", 800))
        self.cell_size = int(get_config("cell_size", 100))
        self.step = int(get_config("lattice_step", 50))
        self.off_street_pct = int(get_config("off_street_factor_pct", 150))
        self.grid_size = self.map_size // self.cell_size

    def snap_point(self, point: Sequence[int]) -> Point:
        """Snap a point to the nearest lattice node inside the map.

        Args:
            point: Coordinates ``(x, y)``.

        Returns:
            The snapped lattice point.
        """

        def _snap(value: int) -> int:
            snapped = ((int(value) + self.step // 2) // self.step) * self.step
            return min(max(snapped, 0), self.map_size)

        return _snap(point[0]), _snap(point[1])

    def is_street_edge(self, a: Point, b: Point) -> bool:
        """Return True if the segment a-b lies on a street line.

        Args:
            a: First endpoint.
            b: Second endpoint.

        Returns:
            True when the segment is axis-aligned along a grid line.
        """
        if a[0] == b[0] and a[0] % self.cell_size == 0:
            return True
        if a[1] == b[1] and a[1] % self.cell_size == 0:
            return True
        return False

    def edge_cost(self, a: Point, b: Point) -> int:
        """Return the traversal cost of the segment a-b.

        Args:
            a: First endpoint.
            b: Second endpoint.

        Returns:
            ``step`` for street segments, a larger value otherwise.
        """
        if self.is_street_edge(a, b):
            return self.step
        return self.step * self.off_street_pct // 100

    def plan(self, start: Sequence[int], goal: Sequence[int]) -> List[Point]:
        """Plan a route from ``start`` to ``goal``.

        The start point itself is not included in the returned list, but the
        goal is (unless start and goal coincide, in which case the list is
        empty). If ``start`` is off the lattice it is snapped first and the
        snapped point becomes the first waypoint.

        Args:
            start: Current position ``(x, y)``.
            goal: Destination ``(x, y)``.

        Returns:
            Ordered list of waypoints, each reachable by an axis-aligned move.
        """
        raw_start = (int(start[0]), int(start[1]))
        s = self.snap_point(raw_start)
        g = self.snap_point(goal)
        nodes = self._route_nodes(s, g)
        if s != raw_start:
            return [s] + nodes
        return nodes

    def _route_nodes(self, s: Point, g: Point) -> List[Point]:
        """Return route waypoints between two lattice nodes (start excluded)."""
        if s == g:
            return []
        if s[0] == g[0] or s[1] == g[1]:
            return self._straight(s, g)
        return self._dijkstra(s, g)

    def _straight(self, s: Point, g: Point) -> List[Point]:
        """Direct line for targets directly above/below or left/right."""
        points: List[Point] = []
        x, y = s
        while (x, y) != g:
            if x != g[0]:
                x += self.step if g[0] > x else -self.step
            else:
                y += self.step if g[1] > y else -self.step
            points.append((x, y))
        return points

    def _neighbors(self, node: Point) -> List[Point]:
        """Return lattice neighbours of ``node`` inside the map."""
        x, y = node
        result: List[Point] = []
        for dx, dy in ((self.step, 0), (-self.step, 0), (0, self.step), (0, -self.step)):
            nx, ny = x + dx, y + dy
            if 0 <= nx <= self.map_size and 0 <= ny <= self.map_size:
                result.append((nx, ny))
        return result

    def _dijkstra(self, s: Point, g: Point) -> List[Point]:
        """Cheapest street-preferring route using Dijkstra's algorithm."""
        dist: Dict[Point, int] = {s: 0}
        prev: Dict[Point, Point] = {}
        heap: List[Tuple[int, Point]] = [(0, s)]
        while heap:
            cost, node = heapq.heappop(heap)
            if node == g:
                break
            if cost > dist.get(node, float("inf")):
                continue
            for nb in self._neighbors(node):
                new_cost = cost + self.edge_cost(node, nb)
                if new_cost < dist.get(nb, float("inf")):
                    dist[nb] = new_cost
                    prev[nb] = node
                    heapq.heappush(heap, (new_cost, nb))
        if g not in dist:
            return []
        path: List[Point] = []
        node = g
        while node != s:
            path.append(node)
            node = prev[node]
        path.reverse()
        return path

    def path_length(self, start: Sequence[int], path: Sequence[Point]) -> int:
        """Return the Manhattan length of ``path`` starting at ``start``.

        Args:
            start: Starting point.
            path: Waypoints following the start point.

        Returns:
            Total travelled distance in map units.
        """
        total = 0
        prev = (int(start[0]), int(start[1]))
        for point in path:
            total += abs(point[0] - prev[0]) + abs(point[1] - prev[1])
            prev = point
        return total
