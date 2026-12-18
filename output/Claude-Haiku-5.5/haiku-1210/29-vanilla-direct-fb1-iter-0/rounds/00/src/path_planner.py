"""Grid-based path planning for riders.

The city is an 8x8 grid of 100x100 cells. Grid lines (x or y divisible by
100) are streets. Planning is done on a lattice with a 50-unit step, so that
both cell centers (e.g. 150, 250) and street intersections (e.g. 100, 200)
are lattice nodes. Edges lying on a street are cheaper than off-street edges,
so routes prefer streets while still reaching cell-center locations.

Riders do not block each other, so no path conflicts or deadlocks can occur.
"""

import heapq
import math
from typing import List, Tuple

import constants as C

Point = Tuple[int, int]


class PathPlanner:
    """Computes waypoint routes between two points on the grid."""

    STREET_COST = 1
    OFF_STREET_COST = 2

    def __init__(self, map_size: int = C.MAP_SIZE,
                 step: int = C.LATTICE_STEP) -> None:
        """Create a planner.

        Args:
            map_size: Side length of the square map in units.
            step: Lattice resolution in units.
        """
        self.map_size = map_size
        self.step = step

    @staticmethod
    def is_street_point(x: int, y: int) -> bool:
        """Return True when the point lies on a street (grid line).

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return x % C.CELL_SIZE == 0 or y % C.CELL_SIZE == 0

    @staticmethod
    def cell_center(x: int, y: int) -> Point:
        """Convert a coordinate to the center point of its grid cell.

        Uses ``center = (coord // 100) * 100 + 50``. Coordinates are clamped
        to the map, and the index 8 (x == 800) is folded into the last cell.

        Args:
            x: X coordinate (0-800).
            y: Y coordinate (0-800).

        Returns:
            Tuple ``(center_x, center_y)``.
        """
        half = C.CELL_SIZE // 2
        last = C.GRID_CELLS - 1
        cx = min(max(int(x), 0, ), C.MAP_SIZE) // C.CELL_SIZE
        cy = min(max(int(y), 0), C.MAP_SIZE) // C.CELL_SIZE
        cx = min(cx, last) * C.CELL_SIZE + half
        cy = min(cy, last) * C.CELL_SIZE + half
        return (cx, cy)

    def snap(self, x: int, y: int) -> Point:
        """Snap an arbitrary point to the nearest lattice node.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            Lattice point inside the map bounds.
        """
        s = self.step
        sx = int(round(x / s)) * s
        sy = int(round(y / s)) * s
        sx = min(max(sx, 0), self.map_size)
        sy = min(max(sy, 0), self.map_size)
        return (sx, sy)

    def plan(self, start, goal) -> List[Point]:
        """Plan a route from ``start`` to ``goal``.

        The returned list excludes ``start`` and ends with ``goal``. The
        route is made of consecutive points that differ on one axis only,
        except the optional first point that snaps an off-lattice start onto
        the lattice, and the final goal point.

        Args:
            start: Starting ``(x, y)``.
            goal: Target ``(x, y)``.

        Returns:
            Ordered list of waypoints. Empty when start equals goal.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []

        start_node = self.snap(*start)
        goal_node = self.snap(*goal)
        path = self._shortest_lattice_path(start_node, goal_node)

        waypoints: List[Point] = []
        if start_node != start:
            waypoints.append(start_node)
        waypoints.extend(path[1:])
        if not waypoints or waypoints[-1] != goal:
            waypoints.append(goal)
        return waypoints

    def _neighbors(self, node: Point):
        """Yield the four axis-aligned lattice neighbours of ``node``."""
        x, y = node
        for dx, dy in ((self.step, 0), (-self.step, 0),
                       (0, self.step), (0, -self.step)):
            nx, ny = x + dx, y + dy
            if 0 <= nx <= self.map_size and 0 <= ny <= self.map_size:
                yield (nx, ny)

    def _edge_cost(self, a: Point, b: Point) -> int:
        """Return the traversal cost of the lattice edge ``a``-``b``.

        An edge is on a street when it runs along a grid line.
        """
        if a[0] == b[0]:
            on_street = a[0] % C.CELL_SIZE == 0
        else:
            on_street = a[1] % C.CELL_SIZE == 0
        return self.STREET_COST if on_street else self.OFF_STREET_COST

    def _shortest_lattice_path(self, src: Point, dst: Point) -> List[Point]:
        """Run Dijkstra on the lattice from ``src`` to ``dst``.

        Returns:
            List of lattice nodes including both endpoints.
        """
        if src == dst:
            return [src]
        dist = {src: 0}
        prev = {}
        heap = [(0, src)]
        while heap:
            d, node = heapq.heappop(heap)
            if node == dst:
                break
            if d > dist.get(node, math.inf):
                continue
            for nb in self._neighbors(node):
                nd = d + self._edge_cost(node, nb)
                if nd < dist.get(nb, math.inf):
                    dist[nb] = nd
                    prev[nb] = node
                    heapq.heappush(heap, (nd, nb))
        if dst not in prev:
            return [src, dst]
        path = [dst]
        while path[-1] != src:
            path.append(prev[path[-1]])
        path.reverse()
        return path
