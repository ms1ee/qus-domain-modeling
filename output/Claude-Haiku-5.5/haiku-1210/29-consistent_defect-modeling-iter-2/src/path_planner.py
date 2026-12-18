"""Grid-based path planning along the city street network.

The map is 800x800 units divided into 100x100 cells. Streets are the grid
lines where x or y is a multiple of 100. Restaurant and customer locations
are always placed on street intersections, so every planned route stays on
streets and consists of straight segments joined by right-angle turns.
"""

import logging
from typing import List, Tuple

logger = logging.getLogger(__name__)

Point = Tuple[int, int]

CELL_SIZE = 100
MAP_SIZE = 800


def _sign(value: int) -> int:
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


def _nearest_street(value: int) -> int:
    """Snap a coordinate to the nearest street line within the map."""
    snapped = int(round(value / CELL_SIZE)) * CELL_SIZE
    return max(0, min(MAP_SIZE, snapped))


class PathPlanner:
    """Computes street-following routes and single movement steps.

    Movement rules:
        * Horizontal movement is preferred while on a horizontal street.
        * Vertical movement is used once the rider is in the target column.
        * A rider directly above or below its target moves straight along
          the shared street (special case handled by ``is_aligned``).
        * Riders that are off-street snap to the nearest street first.
    Riders do not block each other, so no path conflicts can cause a
    deadlock; each rider always has a valid next step toward its target.
    """

    def __init__(self) -> None:
        """Create a path planner (stateless, safe to share)."""
        self.algorithm = "street-first-l-route"

    @staticmethod
    def is_aligned(x: int, y: int, target_x: int, target_y: int) -> bool:
        """Return True if the position shares a row or column with the target.

        This is the special case where the rider is directly above or below
        (or beside) its destination and can move in a straight line.
        """
        return (x == target_x or y == target_y) and (x, y) != (target_x, target_y)

    def next_step(self, x: int, y: int, target_x: int, target_y: int) -> Point:
        """Compute the unit step (dx, dy) that moves the rider toward a target.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            target_x: Target x coordinate.
            target_y: Target y coordinate.

        Returns:
            A tuple (dx, dy) where exactly one component is -1, 0 or 1 and the
            other is 0. Returns (0, 0) when the position equals the target.
        """
        if (x, y) == (target_x, target_y):
            return (0, 0)

        on_horizontal = y % CELL_SIZE == 0
        on_vertical = x % CELL_SIZE == 0

        if on_horizontal and x != target_x:
            return (_sign(target_x - x), 0)
        if on_vertical and y != target_y:
            return (0, _sign(target_y - y))

        if not on_horizontal and not on_vertical:
            # Off-street fallback: move vertically to the nearest street row.
            nearest_y = _nearest_street(y)
            if nearest_y != y:
                return (0, _sign(nearest_y - y))
            nearest_x = _nearest_street(x)
            return (_sign(nearest_x - x), 0)

        logger.debug("No step available from (%s,%s) to (%s,%s)",
                     x, y, target_x, target_y)
        return (0, 0)

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Compute the waypoint list of a street-following route.

        The route goes along the street of the start position first, then turns
        once at the corner to reach the goal.

        Args:
            start: Starting (x, y) position.
            goal: Destination (x, y) position.

        Returns:
            Ordered list of waypoints beginning with ``start`` and ending with
            ``goal``. Consecutive duplicates are removed.
        """
        sx, sy = start
        gx, gy = goal
        if sy % CELL_SIZE == 0:
            corner = (gx, sy)
        else:
            corner = (sx, gy)

        path: List[Point] = [start]
        for point in (corner, goal):
            if point != path[-1]:
                path.append(point)
        return path

    @staticmethod
    def route_length(path: List[Point]) -> int:
        """Return the total Manhattan length of a waypoint path."""
        total = 0
        for (ax, ay), (bx, by) in zip(path, path[1:]):
            total += abs(bx - ax) + abs(by - ay)
        return total
