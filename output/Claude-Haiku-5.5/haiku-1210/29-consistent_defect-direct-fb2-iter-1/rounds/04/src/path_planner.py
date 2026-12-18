"""Grid-based path planning along the street network.

The map is an 800x800 unit area divided into 100x100 cells. Streets run along
every grid line, so the routable nodes are the intersections at multiples of
100. A rider that is not on an intersection first steps onto the nearest
intersection along the road grid. Paths are axis-aligned, prefer straight
segments (direct above/below moves are handled as a special straight-line
case), and minimise the number of right-angle turns among shortest paths.

Conflict avoidance: riders share the street network without reserving
segments, so no two riders can block each other and deadlock cannot occur.
"""

import heapq
from typing import List, Sequence

from order_model import CELL_SIZE, MAP_SIZE, Point, manhattan

_DIRECTIONS = ((1, 0), (0, 1), (-1, 0), (0, -1))


class PathPlanner:
    """Compute street-following routes between grid intersections."""

    def __init__(self, map_size: int = MAP_SIZE,
                 cell_size: int = CELL_SIZE) -> None:
        """Create a planner for a square map.

        Args:
            map_size: Side length of the map in units.
            cell_size: Side length of one grid cell in units.
        """
        self.map_size = map_size
        self.cell_size = cell_size

    def floor_to_node(self, point: Sequence[int]) -> Point:
        """Snap a point down to the nearest intersection at or below it."""
        cs = self.cell_size
        x = max(0, min(self.map_size, int(point[0])))
        y = max(0, min(self.map_size, int(point[1])))
        return ((x // cs) * cs, (y // cs) * cs)

    def is_intersection(self, point: Sequence[int]) -> bool:
        """Return True if ``point`` is a routable grid intersection."""
        x, y = point[0], point[1]
        cs = self.cell_size
        return (0 <= x <= self.map_size and 0 <= y <= self.map_size
                and x % cs == 0 and y % cs == 0)

    def plan(self, start: Sequence[int], goal: Sequence[int]) -> List[Point]:
        """Compute a route from ``start`` to ``goal``.

        If ``start`` is not an intersection, the route first leads onto the
        intersection at or below it (horizontal leg, then vertical leg).

        Args:
            start: Starting point.
            goal: Destination; floored to an intersection.

        Returns:
            Ordered list of points after ``start`` ending at the goal
            intersection. Empty if already there.
        """
        sx, sy = int(start[0]), int(start[1])
        origin = self.floor_to_node((sx, sy))
        target = self.floor_to_node(goal)
        lead: List[Point] = []
        if (sx, sy) != origin:
            if sx != origin[0]:
                lead.append((origin[0], sy))
            if sy != origin[1]:
                lead.append(origin)
        if origin == target:
            return lead
        if origin[0] == target[0] or origin[1] == target[1]:
            body = self._straight(origin, target)
        else:
            body = self._search(origin, target)
        return lead + body

    def plan_route(self, stops: Sequence[Sequence[int]]) -> List[Point]:
        """Chain routes through several stops (multi-destination route).

        Args:
            stops: Ordered stops; the first is the starting position.

        Returns:
            Full point sequence beginning with ``stops[0]``.
        """
        if not stops:
            return []
        route: List[Point] = [(int(stops[0][0]), int(stops[0][1]))]
        for a, b in zip(stops, stops[1:]):
            route.extend(self.plan(a, b))
        return route

    @staticmethod
    def route_length(route: Sequence[Point]) -> int:
        """Return the total Manhattan length of a point sequence."""
        return sum(manhattan(a, b) for a, b in zip(route, route[1:]))

    def _straight(self, start: Point, goal: Point) -> List[Point]:
        """Move directly along a single street (same row or column)."""
        cs = self.cell_size
        dx = (goal[0] > start[0]) - (goal[0] < start[0])
        dy = (goal[1] > start[1]) - (goal[1] < start[1])
        x, y = start
        path: List[Point] = []
        while (x, y) != goal:
            x += dx * cs
            y += dy * cs
            path.append((x, y))
        return path

    def _search(self, start: Point, goal: Point) -> List[Point]:
        """Dijkstra over (node, direction) states minimising (steps, turns)."""
        cs = self.cell_size
        start_state = (start, -1)
        best = {start_state: (0, 0)}
        prev = {}
        heap = [(0, 0, start, -1)]
        final = None
        while heap:
            steps, turns, node, direction = heapq.heappop(heap)
            if best.get((node, direction)) != (steps, turns):
                continue
            if node == goal:
                final = (node, direction)
                break
            for nd, (dx, dy) in enumerate(_DIRECTIONS):
                nx = node[0] + dx * cs
                ny = node[1] + dy * cs
                if not (0 <= nx <= self.map_size and 0 <= ny <= self.map_size):
                    continue
                new_turns = turns + (1 if direction != -1 and direction != nd
                                     else 0)
                new_steps = steps + 1
                key = ((nx, ny), nd)
                if key not in best or (new_steps, new_turns) < best[key]:
                    best[key] = (new_steps, new_turns)
                    prev[key] = (node, direction)
                    heapq.heappush(heap, (new_steps, new_turns, (nx, ny), nd))
        if final is None:
            raise ValueError(f"No route from {start} to {goal}")
        nodes: List[Point] = []
        key = final
        while key != start_state:
            nodes.append(key[0])
            key = prev[key]
        nodes.reverse()
        return nodes
