"""Grid-based path planning on the 8x8 map.

The map is an 800x800 coordinate system split into 8x8 cells of 100x100
units. Streets run along the cell boundaries; riders travel between cell
centres (x, y = index * 100 + 50) along streets. Routes minimise the number
of street segments and, secondarily, the number of right-angle turns.
"""

import heapq
import logging
import math
from typing import List, Sequence, Tuple

logger = logging.getLogger(__name__)

Point = Tuple[int, int]
Cell = Tuple[int, int]


class PathPlanner:
    """Pathfinding logic for riders on the grid map."""

    CELL_SIZE = 100
    GRID_SIZE = 8
    TURN_PENALTY = 0.1
    DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))

    @classmethod
    def to_cell(cls, x: int, y: int) -> Cell:
        """Convert a map coordinate into its grid cell index.

        Coordinates outside the map are clamped to the nearest edge cell,
        and the value 800 (the far edge) maps to the last cell.

        Args:
            x: Horizontal coordinate (0-800).
            y: Vertical coordinate (0-800).

        Returns:
            Tuple ``(column, row)`` of the grid cell.
        """
        col = min(max(x // cls.CELL_SIZE, 0), cls.GRID_SIZE - 1)
        row = min(max(y // cls.CELL_SIZE, 0), cls.GRID_SIZE - 1)
        return col, row

    @classmethod
    def cell_center(cls, cell: Cell) -> Point:
        """Return the centre point of a grid cell.

        Args:
            cell: Tuple ``(column, row)``.

        Returns:
            Tuple ``(center_x, center_y)``.
        """
        half = cls.CELL_SIZE // 2
        return cell[0] * cls.CELL_SIZE + half, cell[1] * cls.CELL_SIZE + half

    @staticmethod
    def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
        """Return the Manhattan distance between two points.

        Args:
            a: First point ``(x, y)``.
            b: Second point ``(x, y)``.

        Returns:
            Manhattan distance in map units.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @classmethod
    def plan_route(cls, start: Sequence[int], goal: Sequence[int]) -> List[Point]:
        """Plan a street route from ``start`` to ``goal``.

        The search is a Dijkstra variant over (cell, heading) states so that
        straight-line movement is preferred over right-angle turns. The
        returned list contains the cell centres to visit in order, excluding
        the start cell. An empty list means the start and goal share a cell.

        Args:
            start: Starting point ``(x, y)``; should be a cell centre.
            goal: Destination point ``(x, y)``.

        Returns:
            Ordered list of waypoint centres ending at the goal cell centre.
        """
        start_cell = cls.to_cell(start[0], start[1])
        goal_cell = cls.to_cell(goal[0], goal[1])
        if start_cell == goal_cell:
            return []

        origin = (start_cell, -1)
        best = {origin: 0.0}
        prev = {}
        heap = [(0.0, start_cell, -1)]

        while heap:
            cost, cell, heading = heapq.heappop(heap)
            state = (cell, heading)
            if cost > best.get(state, math.inf):
                continue
            if cell == goal_cell:
                return cls._reconstruct(prev, state)
            for new_heading, (dx, dy) in enumerate(cls.DIRECTIONS):
                nx, ny = cell[0] + dx, cell[1] + dy
                if not (0 <= nx < cls.GRID_SIZE and 0 <= ny < cls.GRID_SIZE):
                    continue
                turn = heading not in (-1, new_heading)
                new_cost = cost + 1.0 + (cls.TURN_PENALTY if turn else 0.0)
                next_state = ((nx, ny), new_heading)
                if new_cost < best.get(next_state, math.inf):
                    best[next_state] = new_cost
                    prev[next_state] = state
                    heapq.heappush(heap, (new_cost, (nx, ny), new_heading))

        logger.error("No route found from %s to %s", start, goal)
        return []

    @classmethod
    def _reconstruct(cls, prev: dict, state) -> List[Point]:
        """Rebuild the waypoint list from the predecessor map.

        Args:
            prev: Mapping from state to predecessor state.
            state: Final (goal) state.

        Returns:
            Cell centres from the first step to the goal.
        """
        cells = []
        current = state
        while current in prev:
            cells.append(current[0])
            current = prev[current]
        cells.append(current[0])
        cells.reverse()
        return [cls.cell_center(cell) for cell in cells[1:]]

    @classmethod
    def path_distance(cls, start: Sequence[int], goal: Sequence[int]) -> int:
        """Return the street distance in map units between two points.

        Args:
            start: Starting point ``(x, y)``.
            goal: Destination point ``(x, y)``.

        Returns:
            Number of street units along the planned route.
        """
        return len(cls.plan_route(start, goal)) * cls.CELL_SIZE

    @classmethod
    def route_length(cls, points: Sequence[Sequence[int]]) -> int:
        """Return the total Manhattan length of a list of waypoints.

        Args:
            points: Ordered waypoints.

        Returns:
            Total length in map units.
        """
        return sum(cls.manhattan(a, b) for a, b in zip(points, points[1:]))
