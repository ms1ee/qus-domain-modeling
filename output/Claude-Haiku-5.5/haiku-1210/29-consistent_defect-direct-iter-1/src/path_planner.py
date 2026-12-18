"""Grid-based path planning for riders.

Riders move on the street network of the 800x800 map: horizontal and vertical
movement along grid lines (coordinates that are multiples of 100). Movement is
right-angled and straight-line. The planner also provides multi-destination
routes and a simple conflict-avoidance rule that chooses between the two
possible axis orders and waits when both are blocked.
"""

import math
from typing import Iterable, List, Optional, Sequence, Set, Tuple

GRID_CELL_SIZE = 100
MAP_SIZE = 800

Point = Tuple[int, int]


def _toward(current: int, target: int, budget: int) -> Tuple[int, int]:
    """Move one coordinate toward a target using at most ``budget`` units.

    Args:
        current: Current coordinate value.
        target: Target coordinate value.
        budget: Remaining movement budget for this tick.

    Returns:
        Tuple of (new coordinate, remaining budget).
    """
    diff = target - current
    if diff == 0 or budget <= 0:
        return current, budget
    move = min(abs(diff), budget)
    return current + (move if diff > 0 else -move), budget - move


class PathPlanner:
    """Computes street-following movement steps and routes on the grid."""

    GRID_CELL_SIZE = GRID_CELL_SIZE
    MAP_SIZE = MAP_SIZE

    def is_on_street(self, point: Point) -> bool:
        """Return True when a point lies on a street (grid line).

        Args:
            point: Coordinates ``(x, y)``.

        Returns:
            True if ``x`` or ``y`` is a multiple of the grid cell size.
        """
        x, y = point
        return x % self.GRID_CELL_SIZE == 0 or y % self.GRID_CELL_SIZE == 0

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points.

        Args:
            a: First point.
            b: Second point.

        Returns:
            ``|ax - bx| + |ay - by|``.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def step(
        self,
        x: int,
        y: int,
        target_x: int,
        target_y: int,
        speed: int,
        blocked: Optional[Iterable[Point]] = None,
    ) -> Point:
        """Compute the position after one tick of movement toward a target.

        Movement is along the street grid. When the rider is directly above or
        below (or beside) the target, only the single relevant axis is used.
        Two candidate routes are evaluated (x-first and y-first); the first one
        whose end point is not occupied by a blocking rider is chosen. If both
        are blocked, the rider waits in place for this tick. The target point
        is never considered blocked.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            target_x: Target x coordinate.
            target_y: Target y coordinate.
            speed: Maximum movement in units for this tick.
            blocked: Points occupied by other riders (optional).

        Returns:
            The new ``(x, y)`` position.
        """
        target = (target_x, target_y)
        if speed <= 0 or (x, y) == target:
            return (x, y)
        blocked_set: Set[Point] = set(blocked) if blocked else set()
        for first_axis in ("x", "y"):
            candidate = self._advance(x, y, target_x, target_y, speed, first_axis)
            if candidate == (x, y):
                continue
            if candidate not in blocked_set or candidate == target:
                return candidate
        return (x, y)

    @staticmethod
    def _advance(
        x: int,
        y: int,
        target_x: int,
        target_y: int,
        speed: int,
        first_axis: str,
    ) -> Point:
        """Advance a position by up to ``speed`` units along both axes.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            target_x: Target x coordinate.
            target_y: Target y coordinate.
            speed: Movement budget for the tick.
            first_axis: ``"x"`` to move horizontally first, ``"y"`` otherwise.

        Returns:
            The resulting ``(x, y)`` position.
        """
        remaining = speed
        if first_axis == "x":
            x, remaining = _toward(x, target_x, remaining)
            y, remaining = _toward(y, target_y, remaining)
        else:
            y, remaining = _toward(y, target_y, remaining)
            x, remaining = _toward(x, target_x, remaining)
        return x, y

    def build_route(self, start: Point, end: Point) -> List[Point]:
        """Build a right-angle street route between two points.

        The route moves horizontally first, then vertically. Straight routes
        consist of only two points.

        Args:
            start: Starting point.
            end: Destination point.

        Returns:
            List of corner points including ``start`` and ``end``.
        """
        if start == end:
            return [start]
        if start[0] == end[0] or start[1] == end[1]:
            return [start, end]
        return [start, (end[0], start[1]), end]

    def build_multi_route(self, points: Sequence[Point]) -> List[Point]:
        """Build a continuous route through several destinations in order.

        Args:
            points: Ordered list of points to visit.

        Returns:
            Combined list of corner points with consecutive duplicates removed.
        """
        route: List[Point] = []
        for index in range(len(points) - 1):
            segment = self.build_route(points[index], points[index + 1])
            for point in segment:
                if not route or route[-1] != point:
                    route.append(point)
        if len(points) == 1:
            route.append(points[0])
        return route

    def route_length(self, route: Sequence[Point]) -> int:
        """Return the total Manhattan length of a route.

        Args:
            route: List of corner points.

        Returns:
            Sum of segment lengths in units.
        """
        return sum(
            self.manhattan(route[i], route[i + 1]) for i in range(len(route) - 1)
        )

    @staticmethod
    def estimate_ticks(distance: int, speed: int) -> int:
        """Estimate the number of ticks needed to cover a distance.

        Args:
            distance: Distance in units.
            speed: Speed in units per tick.

        Returns:
            Ceiling of ``distance / speed``, or 0 when speed is not positive.
        """
        if speed <= 0:
            return 0
        return int(math.ceil(distance / speed))
