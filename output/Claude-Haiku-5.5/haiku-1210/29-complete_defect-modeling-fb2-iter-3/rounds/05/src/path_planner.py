"""Grid-based path planning for riders.

Paths are computed over the 8x8 cell grid with Dijkstra's algorithm. Entering
a street cell is cheaper than entering a block cell, so routes prefer driving
along streets. Movement between consecutive waypoints is always axis-aligned,
which yields straight segments connected by right-angle turns.
"""

import heapq
import logging
import math
from typing import List, Optional, Sequence, Tuple

from grid_map import Cell, GridMap, Point

logger = logging.getLogger("dispatch.path")


class Route:
    """A planned route through the grid.

    Attributes:
        waypoints: Ordered list of grid cells visited by the route.
        points: Ordered list of coordinate points (start, cell centres, goal).
        total_distance: Length of the route in units (Manhattan distance).
        estimated_time: Estimated number of ticks needed to follow the route.
    """

    def __init__(self, waypoints: List[Cell], points: List[Point],
                 total_distance: int, estimated_time: int) -> None:
        """Create a route description.

        Args:
            waypoints: Cells visited, in order.
            points: Coordinate points, in order.
            total_distance: Route length in units.
            estimated_time: Estimated travel time in ticks.
        """
        self.waypoints = waypoints
        self.points = points
        self.total_distance = total_distance
        self.estimated_time = estimated_time

    def __repr__(self) -> str:
        return (f"Route(distance={self.total_distance}, "
                f"time={self.estimated_time}, points={len(self.points)})")


class PathPlanner:
    """Plans grid-based, street-preferring routes.

    Attributes:
        grid_map: The GridMap the planner operates on.
    """

    STREET_COST = 1
    BLOCK_COST = 2

    def __init__(self, grid_map: Optional[GridMap] = None) -> None:
        """Create a planner.

        Args:
            grid_map: Grid to plan on. A default 8x8 grid is created if None.
        """
        self.grid_map = grid_map if grid_map is not None else GridMap()

    @staticmethod
    def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def _cell_path(self, start_cell: Cell, goal_cell: Cell) -> List[Cell]:
        """Run Dijkstra over the grid and return the cells from start to goal.

        Args:
            start_cell: Cell where the path begins.
            goal_cell: Cell where the path ends.

        Returns:
            List of cells including both start and goal.
        """
        start = start_cell.index
        goal = goal_cell.index
        dist = {start: 0}
        prev = {}
        heap = [(0, start)]
        while heap:
            cost, current = heapq.heappop(heap)
            if current == goal:
                break
            if cost > dist[current]:
                continue
            for neighbor in self.grid_map.neighbors(*current):
                key = neighbor.index
                step = self.STREET_COST if neighbor.is_street else self.BLOCK_COST
                new_cost = cost + step
                if new_cost < dist.get(key, float("inf")):
                    dist[key] = new_cost
                    prev[key] = current
                    heapq.heappush(heap, (new_cost, key))
        if goal not in dist:
            raise RuntimeError(f"no path from {start} to {goal}")
        path = [goal]
        while path[-1] != start:
            path.append(prev[path[-1]])
        path.reverse()
        return [self.grid_map.cell(gx, gy) for gx, gy in path]

    def _segment(self, start: Sequence[int],
                 goal: Sequence[int]) -> Tuple[List[Cell], List[Point]]:
        """Plan a single leg from ``start`` to ``goal``.

        Returns:
            A tuple ``(cells, points)``. ``points`` begins with ``start`` and
            ends with ``goal``.
        """
        start_pt = (int(start[0]), int(start[1]))
        goal_pt = (int(goal[0]), int(goal[1]))
        cells = self._cell_path(self.grid_map.cell_at(*start_pt),
                                self.grid_map.cell_at(*goal_pt))
        points: List[Point] = [start_pt]
        for cell in cells:
            if cell.center != points[-1]:
                points.append(cell.center)
        if points[-1] != goal_pt:
            points.append(goal_pt)
        return cells, points

    def plan(self, start: Sequence[int], goal: Sequence[int]) -> List[Cell]:
        """Return the grid cells from the start cell to the goal cell."""
        return self._segment(start, goal)[0]

    def route_points(self, start: Sequence[int],
                     goal: Sequence[int]) -> List[Point]:
        """Return the coordinate waypoints from ``start`` to ``goal``.

        The first point is ``start`` itself. Consecutive points are connected
        by axis-aligned segments.
        """
        return self._segment(start, goal)[1]

    def build_route(self, stops: Sequence[Sequence[int]], speed: int = 1) -> Route:
        """Build a route that visits several stops in order.

        Args:
            stops: Coordinates to visit in order; the first is the start.
            speed: Movement speed in units per tick, used for the time estimate.

        Returns:
            A Route describing the complete journey.

        Raises:
            ValueError: If fewer than two stops are given.
        """
        if len(stops) < 2:
            raise ValueError("at least two stops are required")
        points: List[Point] = [(int(stops[0][0]), int(stops[0][1]))]
        waypoints: List[Cell] = []
        for start, goal in zip(stops, stops[1:]):
            cells, seg_points = self._segment(start, goal)
            for cell in cells:
                if not waypoints or waypoints[-1].index != cell.index:
                    waypoints.append(cell)
            for point in seg_points[1:]:
                if point != points[-1]:
                    points.append(point)
        total = sum(self.manhattan(points[i], points[i + 1])
                    for i in range(len(points) - 1))
        estimated = math.ceil(total / speed) if speed > 0 else 0
        return Route(waypoints, points, total, estimated)


_DEFAULT_PLANNER: Optional[PathPlanner] = None


def default_planner() -> PathPlanner:
    """Return a shared PathPlanner instance over the standard 8x8 grid."""
    global _DEFAULT_PLANNER
    if _DEFAULT_PLANNER is None:
        _DEFAULT_PLANNER = PathPlanner()
    return _DEFAULT_PLANNER
