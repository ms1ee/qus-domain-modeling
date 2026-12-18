"""Grid-based path planning for riders.

Streets are the grid lines where the x or y coordinate is a multiple of the
cell size. Riders prefer to travel along streets. Routes are returned as a
list of integer points where consecutive points differ by exactly one unit
along a single axis, which lets the rider advance a fixed number of units
per tick.
"""

import logging
from collections import deque
from typing import Dict, List, Optional, Tuple

from config import CELL_SIZE, MAP_SIZE

logger = logging.getLogger(__name__)

Point = Tuple[int, int]

_DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def is_street(x: int, y: int) -> bool:
    """Return True when the point lies on a street (grid line).

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        True if x or y is aligned with a grid line.
    """
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.

    Returns:
        Sum of absolute coordinate differences.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def snap_to_street(x: int, y: int) -> Point:
    """Return the nearest street point reachable by moving along one axis.

    Args:
        x: X coordinate of a point (may be off-street).
        y: Y coordinate of a point (may be off-street).

    Returns:
        A point on a street, ties resolved in candidate order.
    """
    if is_street(x, y):
        return (x, y)
    floor_x = (x // CELL_SIZE) * CELL_SIZE
    ceil_x = min(floor_x + CELL_SIZE, MAP_SIZE)
    floor_y = (y // CELL_SIZE) * CELL_SIZE
    ceil_y = min(floor_y + CELL_SIZE, MAP_SIZE)
    candidates = [(floor_x, y), (ceil_x, y), (x, floor_y), (x, ceil_y)]
    return min(candidates, key=lambda p: manhattan(p, (x, y)))


def straight_steps(a: Point, b: Point) -> List[Point]:
    """Return unit steps from ``a`` to ``b`` along a single axis.

    The start point is excluded and the end point is included.

    Args:
        a: Start point.
        b: End point; must share an x or y coordinate with ``a``.

    Returns:
        List of intermediate and final points.

    Raises:
        ValueError: If the two points are not axis-aligned.
    """
    if a == b:
        return []
    if a[0] != b[0] and a[1] != b[1]:
        raise ValueError(f"Points {a} and {b} are not axis-aligned")
    steps: List[Point] = []
    x, y = a
    dx = (b[0] > x) - (b[0] < x)
    dy = (b[1] > y) - (b[1] < y)
    while (x, y) != b:
        x += dx
        y += dy
        steps.append((x, y))
    return steps


class PathPlanner:
    """Computes unit-step routes between two points on the 800x800 map."""

    @staticmethod
    def is_special_case(start: Point, goal: Point) -> bool:
        """Return True when the goal is directly above/below or left/right of start.

        Such targets are reached by a direct straight-line movement instead of
        the street network.

        Args:
            start: Current position.
            goal: Target position.

        Returns:
            True for an aligned, distinct start and goal.
        """
        return start != goal and (start[0] == goal[0] or start[1] == goal[1])

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Plan a unit-step route from ``start`` to ``goal``.

        Aligned targets use a straight line (special case). Other routes go
        from the start to the nearest street, follow the streets via BFS, and
        finish with a straight segment into the target cell.

        Args:
            start: Current position (integers).
            goal: Destination position (integers).

        Returns:
            Ordered list of points excluding ``start`` and including ``goal``.
            Empty when already at the goal.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        if self.is_special_case(start, goal):
            return straight_steps(start, goal)

        entry = snap_to_street(*start)
        exit_point = snap_to_street(*goal)
        route: List[Point] = [start]
        route.extend(straight_steps(start, entry))
        route.extend(self.street_path(entry, exit_point)[1:])
        route.extend(straight_steps(exit_point, goal))
        return route[1:]

    def street_path(self, src: Point, dst: Point) -> List[Point]:
        """Find the shortest unit-step path that stays on streets (BFS).

        Args:
            src: Street point to start from.
            dst: Street point to reach.

        Returns:
            Path including both ``src`` and ``dst``.

        Raises:
            RuntimeError: If no street path exists (should not happen).
        """
        parent: Dict[Point, Optional[Point]] = {src: None}
        queue = deque([src])
        while queue:
            current = queue.popleft()
            if current == dst:
                break
            cx, cy = current
            for dx, dy in _DIRECTIONS:
                nx, ny = cx + dx, cy + dy
                if not (0 <= nx <= MAP_SIZE and 0 <= ny <= MAP_SIZE):
                    continue
                neighbor = (nx, ny)
                if neighbor in parent or not is_street(nx, ny):
                    continue
                parent[neighbor] = current
                queue.append(neighbor)
        if dst not in parent:
            logger.error("No street path from %s to %s", src, dst)
            raise RuntimeError(f"No street path from {src} to {dst}")
        path: List[Point] = []
        node: Optional[Point] = dst
        while node is not None:
            path.append(node)
            node = parent[node]
        path.reverse()
        return path
