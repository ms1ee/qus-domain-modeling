"""Grid-based path planning on the 800x800 street network.

Streets are the grid lines where the x or y coordinate is a multiple of
100. Cell centres (50, 150, ...) are the restaurant and customer locations.
Each location is served from the street intersection at the top-left corner
of its cell, so routes always run along streets.
"""

import random
from collections import deque
from typing import Dict, List, Optional, Sequence, Tuple

from globalvar import CELL_SIZE, MAP_SIZE

Point = Tuple[int, int]

_DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))


class PathPlanner:
    """Computes unit-step routes along the street network.

    All methods are static or class methods; the planner keeps no state.
    Routes are returned as a list of integer points, excluding the start
    point and including the goal, with one point per unit of distance.
    """

    @staticmethod
    def is_road(x: int, y: int) -> bool:
        """Return True if the point lies on a street.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            True when the point is inside the map and on a grid line.
        """
        if not (0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE):
            return False
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
        """Return the Manhattan distance between two points.

        Args:
            a: First point.
            b: Second point.

        Returns:
            The sum of absolute coordinate differences.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def intersections() -> List[Point]:
        """Return all street intersections of the map.

        Returns:
            A list of (x, y) points at multiples of the cell size.
        """
        steps = MAP_SIZE // CELL_SIZE + 1
        return [(i * CELL_SIZE, j * CELL_SIZE)
                for i in range(steps) for j in range(steps)]

    @classmethod
    def random_intersection(cls) -> Point:
        """Return a random street intersection, used to place riders.

        Returns:
            A random (x, y) intersection point.
        """
        return random.choice(cls.intersections())

    @classmethod
    def plan(cls, start: Sequence[int], goal: Sequence[int]) -> List[Point]:
        """Compute a unit-step street route from ``start`` to ``goal``.

        Special cases:
            * Start and goal identical: an empty route.
            * Goal directly above or below (or left or right of) the start
              on a street line: a straight-line route along that street.
            * Otherwise a breadth-first search over the street network,
              which yields a shortest Manhattan route that prefers streets.

        Args:
            start: Current position.
            goal: Target position.

        Returns:
            The list of route points excluding the start.

        Raises:
            ValueError: If the goal is not on a street.
            RuntimeError: If no route exists.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        if not cls.is_road(*goal):
            raise ValueError(f"Goal {goal} is not on a street")
        if start[0] == goal[0] and start[0] % CELL_SIZE == 0:
            return cls._straight_line(start, goal)
        if start[1] == goal[1] and start[1] % CELL_SIZE == 0:
            return cls._straight_line(start, goal)
        return cls._bfs(start, goal)

    @staticmethod
    def _straight_line(start: Point, goal: Point) -> List[Point]:
        """Return unit steps along an aligned street from start to goal.

        Args:
            start: Starting point, aligned with the goal.
            goal: Target point.

        Returns:
            The route points excluding the start.
        """
        path: List[Point] = []
        x, y = start
        tx, ty = goal
        while (x, y) != (tx, ty):
            if x != tx:
                x += 1 if tx > x else -1
            else:
                y += 1 if ty > y else -1
            path.append((x, y))
        return path

    @classmethod
    def _bfs(cls, start: Point, goal: Point) -> List[Point]:
        """Find a shortest street route with breadth-first search.

        Args:
            start: Starting point.
            goal: Target point on a street.

        Returns:
            The route points excluding the start.

        Raises:
            RuntimeError: If the goal cannot be reached.
        """
        parents: Dict[Point, Optional[Point]] = {start: None}
        queue: deque = deque([start])
        while queue:
            current = queue.popleft()
            if current == goal:
                break
            for dx, dy in _DIRECTIONS:
                nxt = (current[0] + dx, current[1] + dy)
                if nxt in parents or not cls.is_road(*nxt):
                    continue
                parents[nxt] = current
                queue.append(nxt)
        if goal not in parents:
            raise RuntimeError(f"No route from {start} to {goal}")
        path: List[Point] = []
        node: Optional[Point] = goal
        while node is not None and node != start:
            path.append(node)
            node = parents[node]
        path.reverse()
        return path
