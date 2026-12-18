"""Grid-based path planning for the 800x800 dispatch map.

The map is an 8x8 grid of 100x100 cells. Streets are the grid lines where
``x % 100 == 0`` or ``y % 100 == 0``. Restaurants and customers sit at cell
centers (``x % 100 == 50`` and ``y % 100 == 50``); riders move on streets,
so a cell center is reached through its access point on the adjacent street.
"""

import random
from collections import deque
from typing import Deque, Dict, List, Optional, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = 8
CENTER_OFFSET = 50


class PathPlanner:
    """Pathfinding logic restricted to the street network."""

    _road_cache: Optional[List[Point]] = None
    _street_cache: Optional[List[Point]] = None

    @staticmethod
    def in_bounds(x: int, y: int) -> bool:
        """Return True if the point lies inside the 0-800 map.

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE

    @classmethod
    def is_road(cls, x: int, y: int) -> bool:
        """Return True if the point lies on a street.

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return cls.in_bounds(x, y) and (x % CELL_SIZE == 0 or y % CELL_SIZE == 0)

    @staticmethod
    def snap_coordinate(value: int) -> int:
        """Convert a raw coordinate into the center of its grid cell.

        Values are clamped to 0-799 first so that 800 maps to the last cell.

        Args:
            value: Raw coordinate (0-800).

        Returns:
            Cell center coordinate, e.g. 230 -> 250.
        """
        clamped = min(max(int(value), 0), MAP_SIZE - 1)
        return (clamped // CELL_SIZE) * CELL_SIZE + CENTER_OFFSET

    @classmethod
    def snap_point(cls, x: int, y: int) -> Point:
        """Snap both coordinates of a point to cell centers.

        Args:
            x: Raw X coordinate.
            y: Raw Y coordinate.

        Returns:
            Tuple ``(center_x, center_y)``.
        """
        return cls.snap_coordinate(x), cls.snap_coordinate(y)

    @staticmethod
    def access_point(center: Point) -> Point:
        """Return the street point from which a cell center can be reached.

        Args:
            center: Cell center point.
        """
        cx, cy = center
        return cx - CENTER_OFFSET, cy

    @classmethod
    def road_neighbors(cls, x: int, y: int) -> List[Point]:
        """Return the road points adjacent to a road point.

        Args:
            x: X coordinate of a road point.
            y: Y coordinate of a road point.
        """
        result: List[Point] = []
        if y % CELL_SIZE == 0:
            for nx in (x - 1, x + 1):
                if cls.is_road(nx, y):
                    result.append((nx, y))
        if x % CELL_SIZE == 0:
            for ny in (y - 1, y + 1):
                if cls.is_road(x, ny):
                    result.append((x, ny))
        return result

    @staticmethod
    def _straight_path(start: Point, goal: Point) -> Optional[List[Point]]:
        """Return a direct path when start and goal share a street line.

        This is the special case of a target directly above or below (or
        left or right of) the rider on the same street.

        Args:
            start: Start road point.
            goal: Goal road point.

        Returns:
            List of points excluding ``start`` and including ``goal``, or
            None if the two points do not share a street line.
        """
        sx, sy = start
        gx, gy = goal
        if sx == gx and sx % CELL_SIZE == 0:
            step = 1 if gy > sy else -1
            return [(sx, y) for y in range(sy + step, gy + step, step)]
        if sy == gy and sy % CELL_SIZE == 0:
            step = 1 if gx > sx else -1
            return [(x, sy) for x in range(sx + step, gx + step, step)]
        return None

    @classmethod
    def find_path(cls, start: Point, goal: Point) -> List[Point]:
        """Compute a shortest street path between two road points.

        Args:
            start: Current position (must be on a street).
            goal: Destination (must be on a street).

        Returns:
            List of points from the step after ``start`` up to and including
            ``goal``. Empty if already there or unreachable.
        """
        if start == goal:
            return []
        if not (cls.is_road(*start) and cls.is_road(*goal)):
            return []
        straight = cls._straight_path(start, goal)
        if straight is not None:
            return straight

        parent: Dict[Point, Optional[Point]] = {start: None}
        queue: Deque[Point] = deque([start])
        while queue:
            current = queue.popleft()
            if current == goal:
                break
            for nxt in cls.road_neighbors(*current):
                if nxt not in parent:
                    parent[nxt] = current
                    queue.append(nxt)

        if goal not in parent:
            return []
        path: List[Point] = []
        node: Optional[Point] = goal
        while node is not None and node != start:
            path.append(node)
            node = parent[node]
        path.reverse()
        return path

    @staticmethod
    def free_path(start: Point, goal: Point) -> List[Point]:
        """Return an axis-aligned fallback path ignoring the street network.

        Used only when a rider is not on a street or no street route exists,
        so that the rider still makes progress toward the target.

        Args:
            start: Current position.
            goal: Destination.

        Returns:
            Points from the step after ``start`` up to ``goal``.
        """
        points: List[Point] = []
        x, y = start
        gx, gy = goal
        while x != gx:
            x += 1 if gx > x else -1
            points.append((x, y))
        while y != gy:
            y += 1 if gy > y else -1
            points.append((x, y))
        return points

    @classmethod
    def path_length(cls, start: Point, goal: Point) -> int:
        """Return the number of unit steps between two road points.

        Args:
            start: Start road point.
            goal: Goal road point.

        Returns:
            Step count, or -1 if the goal is unreachable.
        """
        if start == goal:
            return 0
        path = cls.find_path(start, goal)
        return len(path) if path else -1

    @classmethod
    def road_points(cls) -> List[Point]:
        """Return (and cache) every integer point on the street network."""
        if cls._road_cache is None:
            cls._road_cache = [
                (x, y)
                for x in range(MAP_SIZE + 1)
                for y in range(MAP_SIZE + 1)
                if cls.is_road(x, y)
            ]
        return cls._road_cache

    @classmethod
    def street_points(cls) -> List[Point]:
        """Return (and cache) road points that are not intersections.

        Intersections (both coordinates at integer hundreds) are reserved
        for the location points described in the PRD, so riders are
        spawned only on street segments.
        """
        if cls._street_cache is None:
            cls._street_cache = [
                (x, y)
                for (x, y) in cls.road_points()
                if (x % CELL_SIZE == 0) != (y % CELL_SIZE == 0)
            ]
        return cls._street_cache

    @classmethod
    def random_road_point(cls) -> Point:
        """Return a random street point (not an intersection) for a new rider."""
        return random.choice(cls.street_points())
