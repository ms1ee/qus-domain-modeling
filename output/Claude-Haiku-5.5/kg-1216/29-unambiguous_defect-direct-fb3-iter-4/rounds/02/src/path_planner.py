"""Grid-based path planning for the food delivery simulator.

Coordinate model
----------------
The map is an 800x800 unit area divided into an 8x8 grid of 100x100 cells.

* Grid lines (streets) are the points where ``x % 100 == 0`` or
  ``y % 100 == 0``. Riders may only travel along streets.
* Cell centers (``x % 100 == 50`` and ``y % 100 == 50``) are the restaurant
  and customer locations. Order coordinates are snapped to these centers.
* Each cell center is reached from one of the four adjacent street points
  (its "access points"). The final step from an access point into the
  center is the special approach case (entering a restaurant or customer
  location directly above, below, left or right of a street).

Path planning uses breadth-first search over street points only, so routes
always prioritize streets and use right-angle turns. Riders never block each
other (they may share a street), which means no deadlock can occur; path
conflicts are therefore resolved by simply allowing shared use of streets.
"""

from collections import deque
from typing import Deque, Dict, Iterable, List, Optional, Sequence, Set, Tuple

import config

Point = Tuple[int, int]


class PathPlanner:
    """Stateless helper providing grid geometry and route computation."""

    # ------------------------------------------------------------------
    # Geometry helpers
    # ------------------------------------------------------------------
    @staticmethod
    def in_bounds(point: Point) -> bool:
        """Return True if ``point`` lies inside the 0..MAP_SIZE square.

        Args:
            point: ``(x, y)`` coordinate.
        """
        x, y = point
        return 0 <= x <= config.MAP_SIZE and 0 <= y <= config.MAP_SIZE

    @classmethod
    def is_road(cls, point: Point) -> bool:
        """Return True if ``point`` lies on a street (grid line).

        Args:
            point: ``(x, y)`` coordinate.
        """
        if not cls.in_bounds(point):
            return False
        x, y = point
        cell = config.CELL_SIZE
        return x % cell == 0 or y % cell == 0

    @classmethod
    def is_intersection(cls, point: Point) -> bool:
        """Return True if ``point`` is a street intersection.

        Args:
            point: ``(x, y)`` coordinate.
        """
        if not cls.in_bounds(point):
            return False
        x, y = point
        cell = config.CELL_SIZE
        return x % cell == 0 and y % cell == 0

    @classmethod
    def is_cell_center(cls, point: Point) -> bool:
        """Return True if ``point`` is a restaurant/customer cell center.

        Args:
            point: ``(x, y)`` coordinate.
        """
        if not cls.in_bounds(point):
            return False
        x, y = point
        cell = config.CELL_SIZE
        half = cell // 2
        return x % cell == half and y % cell == half

    @staticmethod
    def to_cell_center(x: int, y: int) -> Point:
        """Snap an arbitrary coordinate to the center of its grid cell.

        Uses ``center = (grid // 100) * 100 + 50`` per axis. Values outside
        0..MAP_SIZE are clamped first and the index is capped at the last
        column/row so that x=800 maps to the last cell.

        Args:
            x: Horizontal coordinate.
            y: Vertical coordinate.

        Returns:
            The ``(center_x, center_y)`` tuple.
        """
        cell = config.CELL_SIZE
        last = config.GRID_SIZE - 1
        clamped_x = min(max(int(x), 0), config.MAP_SIZE)
        clamped_y = min(max(int(y), 0), config.MAP_SIZE)
        col = min(clamped_x // cell, last)
        row = min(clamped_y // cell, last)
        return (col * cell + cell // 2, row * cell + cell // 2)

    @staticmethod
    def access_points(center: Point) -> List[Point]:
        """Return the street points adjacent to a cell center.

        Args:
            center: A cell center coordinate.

        Returns:
            Up to four street points (left, right, above and below the center).
        """
        cx, cy = center
        half = config.CELL_SIZE // 2
        candidates = [(cx + half, cy), (cx - half, cy), (cx, cy + half), (cx, cy - half)]
        return [p for p in candidates if PathPlanner.is_road(p)]

    @staticmethod
    def intersections() -> List[Point]:
        """Return every street intersection on the map (used for spawning)."""
        step = config.CELL_SIZE
        return [
            (x, y)
            for x in range(0, config.MAP_SIZE + 1, step)
            for y in range(0, config.MAP_SIZE + 1, step)
        ]

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points.

        Args:
            a: First point.
            b: Second point.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def straight_segment(a: Point, b: Point) -> List[Point]:
        """Return unit-step points from ``a`` to ``b`` inclusive.

        The segment moves horizontally first and then vertically. For
        axis-aligned endpoints this is a straight line.

        Args:
            a: Start point.
            b: End point.
        """
        points = [a]
        x, y = a
        bx, by = b
        while x != bx:
            x += 1 if bx > x else -1
            points.append((x, y))
        while y != by:
            y += 1 if by > y else -1
            points.append((x, y))
        return points

    @classmethod
    def neighbors(cls, point: Point) -> Iterable[Point]:
        """Yield the four unit-step neighbours of ``point`` that are streets.

        Args:
            point: Street point.
        """
        x, y = point
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            candidate = (x + dx, y + dy)
            if cls.is_road(candidate):
                yield candidate

    # ------------------------------------------------------------------
    # Path search
    # ------------------------------------------------------------------
    @classmethod
    def _bfs(cls, sources: Sequence[Point], targets: Set[Point]) -> List[Point]:
        """Multi-source breadth-first search over street points.

        Args:
            sources: Street points where the search starts.
            targets: Street points that terminate the search.

        Returns:
            The street path from the chosen source to the reached target.

        Raises:
            RuntimeError: If no target can be reached.
        """
        parent: Dict[Point, Optional[Point]] = {}
        queue: Deque[Point] = deque()
        found: Optional[Point] = None

        for source in sources:
            if source not in parent:
                parent[source] = None
                queue.append(source)
                if source in targets and found is None:
                    found = source

        while found is None and queue:
            current = queue.popleft()
            for neighbor in cls.neighbors(current):
                if neighbor in parent:
                    continue
                parent[neighbor] = current
                if neighbor in targets:
                    found = neighbor
                    break
                queue.append(neighbor)

        if found is None:
            raise RuntimeError("no street path between the given points")

        path: List[Point] = []
        node: Optional[Point] = found
        while node is not None:
            path.append(node)
            node = parent[node]
        path.reverse()
        return path

    @classmethod
    def find_path(cls, start: Point, goal: Point) -> List[Point]:
        """Compute a unit-step route from ``start`` to ``goal``.

        ``start`` and ``goal`` may be street points or cell centers. Cell
        centers are entered and left through their adjacent access points.
        The returned list excludes ``start`` and includes ``goal``. Every
        consecutive pair of points differs by exactly one unit on one axis.

        Args:
            start: Current position.
            goal: Destination position.

        Returns:
            The list of points to visit in order (empty if already there).

        Raises:
            ValueError: If a point is out of bounds or is neither a street
                point nor a cell center.
            RuntimeError: If no route exists.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        if not cls.in_bounds(start) or not cls.in_bounds(goal):
            raise ValueError(f"point out of bounds: start={start}, goal={goal}")

        if cls.is_road(start):
            sources = [start]
        elif cls.is_cell_center(start):
            sources = cls.access_points(start)
        else:
            raise ValueError(f"start point {start} is not on a street or cell center")

        if cls.is_road(goal):
            targets = {goal}
        elif cls.is_cell_center(goal):
            targets = set(cls.access_points(goal))
        else:
            raise ValueError(f"goal point {goal} is not on a street or cell center")

        road = cls._bfs(sources, targets)

        points: List[Point] = [start]
        if not cls.is_road(start):
            points.extend(cls.straight_segment(start, road[0])[1:])
        points.extend(road[1:])
        if not cls.is_road(goal):
            points.extend(cls.straight_segment(road[-1], goal)[1:])
        return points[1:]

    @classmethod
    def plan_route(cls, start: Point, restaurant: Point, customer: Point) -> List[Point]:
        """Compute the continuous route start -> restaurant -> customer.

        Args:
            start: Starting position (e.g. rider location).
            restaurant: Restaurant cell center.
            customer: Customer cell center.

        Returns:
            The full list of points, beginning with ``start``.
        """
        route: List[Point] = [(int(start[0]), int(start[1]))]
        route.extend(cls.find_path(start, restaurant))
        route.extend(cls.find_path(restaurant, customer))
        return route
