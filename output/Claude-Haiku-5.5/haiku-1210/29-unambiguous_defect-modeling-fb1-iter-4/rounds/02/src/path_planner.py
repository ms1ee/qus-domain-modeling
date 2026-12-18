"""Grid-based path planning for the 800x800 street map.

The map is an 8x8 grid of 100x100 cells. Street lines are the lattice lines
where ``x % 100 == 0`` or ``y % 100 == 0``. Restaurant and customer locations
are cell centers (``x % 100 == 50`` and ``y % 100 == 50``), which lie inside
blocks and are reachable only from an adjacent street point. The planner
works on a lattice with a step of 50 units.
"""

import heapq
import logging
from typing import List, Optional, Tuple

Point = Tuple[int, int]

logger = logging.getLogger(__name__)

GRID_SIZE = 8
CELL_SIZE = 100
MAP_SIZE = GRID_SIZE * CELL_SIZE
LATTICE_STEP = CELL_SIZE // 2
STREET_COST = 1
OFF_STREET_COST = 2


class PathPlanner:
    """Compute street-preferring paths on the grid map.

    Attributes:
        grid_size: Number of cells per side (8).
        cell_size: Side length of one cell in units (100).
        map_size: Side length of the whole map in units (800).
        step: Lattice resolution in units (50).
    """

    def __init__(self, grid_size: int = GRID_SIZE, cell_size: int = CELL_SIZE) -> None:
        """Create a planner for a square grid.

        Args:
            grid_size: Number of cells per side.
            cell_size: Side length of one cell in units.
        """
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.map_size = grid_size * cell_size
        self.step = cell_size // 2
        self._road_points: List[Point] = [
            (x, y)
            for x in range(0, self.map_size + 1, self.step)
            for y in range(0, self.map_size + 1, self.step)
            if self.is_road((x, y))
        ]

    def in_bounds(self, point: Point) -> bool:
        """Return True if ``point`` lies inside the map."""
        x, y = point
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_road(self, point: Point) -> bool:
        """Return True if ``point`` lies on a street (grid line)."""
        x, y = point
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_intersection(self, point: Point) -> bool:
        """Return True if ``point`` is a street intersection."""
        x, y = point
        return x % self.cell_size == 0 and y % self.cell_size == 0

    def cell_center(self, point: Point) -> Point:
        """Return the center point of the cell containing ``point``."""
        x = min(max(int(point[0]), 0), self.map_size)
        y = min(max(int(point[1]), 0), self.map_size)
        cx = min(x // self.cell_size, self.grid_size - 1)
        cy = min(y // self.cell_size, self.grid_size - 1)
        half = self.cell_size // 2
        return (cx * self.cell_size + half, cy * self.cell_size + half)

    def neighbors(self, point: Point) -> List[Point]:
        """Return the 4-connected in-bounds neighbors of ``point``."""
        x, y = point
        candidates = [
            (x + self.step, y),
            (x - self.step, y),
            (x, y + self.step),
            (x, y - self.step),
        ]
        return [p for p in candidates if self.in_bounds(p)]

    def road_points(self) -> List[Point]:
        """Return a copy of all street lattice points."""
        return list(self._road_points)

    def road_spawn_point(self, index: int) -> Point:
        """Return a street point selected by ``index`` (wrapped to range).

        Args:
            index: Arbitrary non-negative selector, e.g. a rider id.

        Returns:
            A point lying on a road.
        """
        return self._road_points[index % len(self._road_points)]

    @staticmethod
    def is_aligned(a: Point, b: Point) -> bool:
        """Return True if two points share an x or y coordinate."""
        return a[0] == b[0] or a[1] == b[1]

    def find_path(self, start: Point, goal: Point) -> List[Point]:
        """Find a path from ``start`` to ``goal``.

        The path excludes ``start`` and includes ``goal``. Streets are
        preferred: stepping off a street costs more than staying on one.
        Points directly above or below each other on a street are handled
        by a straight-line special case.

        Args:
            start: Starting point.
            goal: Destination point.

        Returns:
            Ordered list of lattice waypoints. Empty if already at ``goal``
            or if the goal cannot be reached.

        Raises:
            ValueError: If either point lies outside the map.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if not self.in_bounds(start) or not self.in_bounds(goal):
            raise ValueError(f"point outside map: start={start}, goal={goal}")
        if start == goal:
            return []
        if self.is_aligned(start, goal):
            straight = self._straight_street_path(start, goal)
            if straight is not None:
                return straight
        return self._dijkstra(start, goal)

    def _straight_street_path(self, start: Point, goal: Point) -> Optional[List[Point]]:
        """Return a straight path if the connecting line is a street.

        Args:
            start: Starting point, aligned with ``goal``.
            goal: Destination point.

        Returns:
            The straight waypoint list, or None if an intermediate point
            is off-street.
        """
        dx = self._sign(goal[0] - start[0]) * self.step
        dy = self._sign(goal[1] - start[1]) * self.step
        points: List[Point] = []
        current = start
        while current != goal:
            current = (current[0] + dx, current[1] + dy)
            points.append(current)
        for point in points[:-1]:
            if not self.is_road(point):
                return None
        return points

    @staticmethod
    def _sign(value: int) -> int:
        """Return -1, 0 or 1 according to the sign of ``value``."""
        if value > 0:
            return 1
        if value < 0:
            return -1
        return 0

    def _dijkstra(self, start: Point, goal: Point) -> List[Point]:
        """Run a street-preferring Dijkstra search from start to goal.

        Args:
            start: Starting point.
            goal: Destination point.

        Returns:
            Waypoint list excluding start, or an empty list if unreachable.
        """
        best_cost = {start: 0}
        previous = {}
        heap = [(0, start)]
        while heap:
            cost, point = heapq.heappop(heap)
            if point == goal:
                break
            if cost > best_cost.get(point, float("inf")):
                continue
            for nxt in self.neighbors(point):
                if not (self.is_road(nxt) or nxt == goal or nxt == start):
                    continue
                step_cost = STREET_COST if self.is_road(nxt) else OFF_STREET_COST
                new_cost = cost + step_cost
                if new_cost < best_cost.get(nxt, float("inf")):
                    best_cost[nxt] = new_cost
                    previous[nxt] = point
                    heapq.heappush(heap, (new_cost, nxt))
        if goal not in previous:
            logger.warning("no path from %s to %s", start, goal)
            return []
        path: List[Point] = []
        current = goal
        while current != start:
            path.append(current)
            current = previous[current]
        path.reverse()
        return path

    def plan_route(self, start: Point, stops: List[Point]) -> List[Point]:
        """Plan a continuous route visiting ``stops`` in the given order.

        Args:
            start: Starting point.
            stops: Ordered destinations, e.g. restaurant then customer.

        Returns:
            Concatenated waypoint list excluding the start point.
        """
        route: List[Point] = []
        current = start
        for stop in stops:
            route.extend(self.find_path(current, stop))
            current = stop
        return route

    def path_length(self, start: Point, path: List[Point]) -> int:
        """Return the Manhattan length of a waypoint path from ``start``."""
        total = 0
        current = start
        for point in path:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = point
        return total


DEFAULT_PLANNER = PathPlanner()
