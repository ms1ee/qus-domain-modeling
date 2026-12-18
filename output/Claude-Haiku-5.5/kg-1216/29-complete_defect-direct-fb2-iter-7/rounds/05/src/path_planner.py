"""Grid-based path planning for the 8x8 food delivery street network.

The map is an 800x800 coordinate system divided into 8x8 cells of 100x100
units. Each cell has a center node at ``index * 100 + 50``. Streets connect
horizontally and vertically adjacent center nodes. Routes minimise a cost that
adds a penalty for every right-angle turn, so straight streets are preferred.
"""

import heapq
import logging
import math
from typing import Any, Iterable, List, Tuple

from config import CONFIG

logger = logging.getLogger("dispatch.path")

Point = Tuple[int, int]


class PathPlanner:
    """Static helpers for coordinate conversion and grid pathfinding."""

    MAP_SIZE = 800
    CELL_SIZE = 100
    GRID_SIZE = 8
    CENTER_OFFSET = 50
    DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))

    @classmethod
    def validate_coordinate(cls, value: Any) -> int:
        """Ensure a coordinate is an integer within the map range.

        Args:
            value: Candidate coordinate.

        Returns:
            The validated integer coordinate.

        Raises:
            ValueError: If the value is not an integer or is outside 0-800.
        """
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"coordinate must be an integer, got {value!r}")
        if not 0 <= value <= cls.MAP_SIZE:
            raise ValueError(f"coordinate {value} out of range 0-{cls.MAP_SIZE}")
        return value

    @classmethod
    def grid_index(cls, value: int) -> int:
        """Convert a coordinate to a cell index.

        Coordinate 800 (the map boundary) maps to the last cell (index 7).

        Args:
            value: Coordinate in units.

        Returns:
            Cell index in the range 0-7.
        """
        index = int(value) // cls.CELL_SIZE
        return min(max(index, 0), cls.GRID_SIZE - 1)

    @classmethod
    def to_grid_center(cls, x: int, y: int) -> Point:
        """Return the center node of the cell containing (x, y).

        Uses ``center = (grid // 100) * 100 + 50`` for each axis.

        Args:
            x: X coordinate in units.
            y: Y coordinate in units.

        Returns:
            Tuple ``(center_x, center_y)``.
        """
        center_x = cls.grid_index(x) * cls.CELL_SIZE + cls.CENTER_OFFSET
        center_y = cls.grid_index(y) * cls.CELL_SIZE + cls.CENTER_OFFSET
        return center_x, center_y

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points in units."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @classmethod
    def path_length(cls, path: List[Point]) -> int:
        """Return the total street length of a node path in units."""
        return sum(cls.manhattan(a, b) for a, b in zip(path, path[1:]))

    @classmethod
    def _in_bounds(cls, x: int, y: int) -> bool:
        """Return True if a node center lies inside the grid."""
        low = cls.CENTER_OFFSET
        high = (cls.GRID_SIZE - 1) * cls.CELL_SIZE + cls.CENTER_OFFSET
        return low <= x <= high and low <= y <= high

    @classmethod
    def _reconstruct(cls, parent: dict, key: Tuple[Point, int]) -> List[Point]:
        """Rebuild the node sequence ending at ``key`` from the parent map."""
        path: List[Point] = []
        current = key
        while True:
            path.append(current[0])
            if current not in parent:
                break
            current = parent[current]
        path.reverse()
        return path

    @classmethod
    def plan(cls, start: Iterable[int], goal: Iterable[int]) -> List[Point]:
        """Compute a street path between two positions.

        Both positions are snapped to their cell centers first. The returned
        list starts with the snapped start node and ends with the snapped goal
        node. Paths prefer straight streets: each turn adds ``turn_cost``.
        Movement is restricted to the street network, so a rider located
        directly above or below the goal follows a single straight line.

        Args:
            start: ``(x, y)`` start position.
            goal: ``(x, y)`` goal position.

        Returns:
            Ordered list of node centers. A single element if already there.
        """
        start_x, start_y = start
        goal_x, goal_y = goal
        origin = cls.to_grid_center(start_x, start_y)
        target = cls.to_grid_center(goal_x, goal_y)
        if origin == target:
            return [origin]

        step_cost = int(CONFIG["step_cost"])
        turn_cost = int(CONFIG["turn_cost"])
        best = {(origin, -1): 0}
        parent: dict = {}
        heap = [(0, origin[0], origin[1], -1)]
        while heap:
            cost, x, y, direction = heapq.heappop(heap)
            node = (x, y)
            if cost > best.get((node, direction), math.inf):
                continue
            if node == target:
                return cls._reconstruct(parent, (node, direction))
            for next_dir, (dx, dy) in enumerate(cls.DIRECTIONS):
                nx = x + dx * cls.CELL_SIZE
                ny = y + dy * cls.CELL_SIZE
                if not cls._in_bounds(nx, ny):
                    continue
                turning = direction != -1 and direction != next_dir
                new_cost = cost + step_cost + (turn_cost if turning else 0)
                key = ((nx, ny), next_dir)
                if new_cost < best.get(key, math.inf):
                    best[key] = new_cost
                    parent[key] = (node, direction)
                    heapq.heappush(heap, (new_cost, nx, ny, next_dir))
        logger.error("No path found from %s to %s", origin, target)
        return [origin]

    @classmethod
    def plan_route(cls, points: List[Iterable[int]]) -> List[Point]:
        """Plan one continuous route through several destinations in order.

        Used for the rider's multi-destination path, e.g. current position ->
        restaurant -> customer. Shared junction nodes are not duplicated.

        Args:
            points: Ordered list of ``(x, y)`` positions.

        Returns:
            Concatenated list of node centers for the whole route.
        """
        if not points:
            return []
        first = points[0]
        route: List[Point] = [cls.to_grid_center(first[0], first[1])]
        for point in points[1:]:
            segment = cls.plan(route[-1], point)
            route.extend(segment[1:])
        return route
