"""Grid-based path planning for riders.

The city is an 800x800 unit map divided into 100x100 cells. Restaurant and
customer locations are street intersections (both coordinates multiples of
100). A point with exactly one coordinate that is a multiple of 100 lies on a
street; any other point is off the street network.

Movement follows the streets:
    * On a horizontal street (y % 100 == 0) the rider moves horizontally.
    * On a vertical street (x % 100 == 0, y off-grid) the rider moves
      vertically only up to the next intersection, then turns.
    * When directly above, below, or level with the target the rider moves
      straight toward it (special case).

Movement is non-blocking: riders may share a street segment, so no rider ever
waits on another. This removes the possibility of deadlock.
"""

import math
from typing import List, Sequence, Tuple

GRID_CELL = 100
GRID_CELLS = 8
MAP_SIZE = GRID_CELL * GRID_CELLS
MAX_GRID_COORD = MAP_SIZE - GRID_CELL

_UNLIMITED = float("inf")

Point = Tuple[int, int]


class PathPlanner:
    """Computes street-following routes and single-tick movement steps."""

    @staticmethod
    def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
        """Return the Manhattan distance between two points.

        Args:
            a: First point as (x, y).
            b: Second point as (x, y).

        Returns:
            The sum of absolute differences of the x and y coordinates.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def is_on_street(x: int, y: int) -> bool:
        """Return True if the point lies on a street (a grid line).

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            True when x or y is a multiple of the grid cell size.
        """
        return x % GRID_CELL == 0 or y % GRID_CELL == 0

    @staticmethod
    def _choose_move(x: int, y: int, target_x: int,
                     target_y: int) -> Tuple[str, float]:
        """Decide the axis of the next move and how far it may go.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            target_x: Target X coordinate.
            target_y: Target Y coordinate.

        Returns:
            Tuple ``(axis, limit)`` where axis is "x" or "y" and limit is the
            maximum distance of this move segment.
        """
        if x == target_x:
            return "y", _UNLIMITED
        if y == target_y:
            return "x", _UNLIMITED
        on_horizontal = y % GRID_CELL == 0
        on_vertical = x % GRID_CELL == 0
        if on_horizontal:
            return "x", _UNLIMITED
        if on_vertical:
            # Off-grid y on a vertical street: go to the next intersection
            # in the direction of travel before turning.
            if target_y > y:
                return "y", GRID_CELL - (y % GRID_CELL)
            return "y", y % GRID_CELL
        return "x", _UNLIMITED

    def step(self, x: int, y: int, target_x: int, target_y: int,
             speed: int) -> Tuple[int, int, bool]:
        """Advance a position by up to ``speed`` units toward a target.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            target_x: Target X coordinate.
            target_y: Target Y coordinate.
            speed: Maximum number of units to travel this tick.

        Returns:
            A tuple ``(new_x, new_y, special_case)``. ``special_case`` is True
            when the new position is directly above, below, or level with the
            target without being on it.

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        remaining = speed
        while remaining > 0 and (x, y) != (target_x, target_y):
            axis, limit = self._choose_move(x, y, target_x, target_y)
            if axis == "x":
                delta = int(min(remaining, abs(target_x - x), limit))
                x += delta if target_x > x else -delta
            else:
                delta = int(min(remaining, abs(target_y - y), limit))
                y += delta if target_y > y else -delta
            if delta <= 0:  # pragma: no cover - safety against stalls
                break
            remaining -= delta
        at_target = (x, y) == (target_x, target_y)
        special = (not at_target) and (x == target_x or y == target_y)
        return x, y, special

    def plan_route(self, start: Point, stops: Sequence[Point]) -> List[Point]:
        """Build a street-following polyline from a start point through stops.

        Each leg moves horizontally first and then vertically, producing right
        angle corners. Duplicate consecutive points are skipped.

        Args:
            start: Starting point as (x, y).
            stops: Ordered destinations as (x, y) pairs.

        Returns:
            List of corner and stop points, beginning with ``start``.
        """
        path: List[Point] = [(int(start[0]), int(start[1]))]
        cur_x, cur_y = path[0]
        for stop_x, stop_y in stops:
            if (cur_x, cur_y) == (stop_x, stop_y):
                continue
            if cur_x != stop_x and cur_y != stop_y:
                path.append((stop_x, cur_y))
            path.append((stop_x, stop_y))
            cur_x, cur_y = stop_x, stop_y
        return path

    @staticmethod
    def route_length(route: Sequence[Point]) -> int:
        """Return the total Manhattan length of a polyline route.

        Args:
            route: Ordered list of points.

        Returns:
            Sum of the Manhattan lengths of all consecutive segments.
        """
        total = 0
        for (ax, ay), (bx, by) in zip(route, route[1:]):
            total += abs(ax - bx) + abs(ay - by)
        return total

    @staticmethod
    def estimate_ticks(length: int, speed: int) -> int:
        """Estimate how many ticks a route of the given length requires.

        Args:
            length: Route length in units.
            speed: Rider speed in units per tick.

        Returns:
            The number of ticks rounded up, or 0 if speed is not positive.
        """
        if speed <= 0:
            return 0
        return int(math.ceil(length / speed))
