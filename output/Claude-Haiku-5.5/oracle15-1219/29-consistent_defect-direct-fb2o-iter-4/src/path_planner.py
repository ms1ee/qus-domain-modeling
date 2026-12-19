"""Grid-based path planning for food delivery riders.

The city is an 800x800 unit plane divided into 100x100 unit cells. Streets
are the grid lines: every point whose x or y coordinate is a multiple of
100. Restaurants and customers sit on integer-hundred points (intersections).

Riders always travel along streets with right-angle turns. They move
horizontally first and then vertically, so every intermediate point lies
on a street. Riders never block one another, so no deadlock can occur;
overlapping paths on the same street are allowed.
"""

import math
from typing import List, Sequence, Tuple

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE  # 8 cells per axis

Point = Tuple[int, int]


def clamp_coordinate(value: int) -> int:
    """Clamp a coordinate into the map range ``[0, MAP_SIZE]``.

    Args:
        value: Raw coordinate.

    Returns:
        The clamped integer coordinate.
    """
    return max(0, min(MAP_SIZE, int(value)))


def snap_to_grid(x: int, y: int) -> Point:
    """Convert a coordinate to the top-left corner of its grid cell.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        A ``(x, y)`` tuple where both values are multiples of 100.
    """
    gx = clamp_coordinate(x) // CELL_SIZE * CELL_SIZE
    gy = clamp_coordinate(y) // CELL_SIZE * CELL_SIZE
    return gx, gy


def cell_center(x: int, y: int) -> Point:
    """Return the centre point of the grid cell containing ``(x, y)``.

    Uses ``center = (grid // 100) * 100 + 50`` with the cell index capped
    at the last cell of the 8x8 grid.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        The cell centre as an ``(x, y)`` tuple.
    """
    cx = min(clamp_coordinate(x) // CELL_SIZE, GRID_CELLS - 1) * CELL_SIZE + 50
    cy = min(clamp_coordinate(y) // CELL_SIZE, GRID_CELLS - 1) * CELL_SIZE + 50
    return cx, cy


def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.

    Returns:
        ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class PathPlanner:
    """Pathfinding helpers for street-following riders."""

    @staticmethod
    def is_street(x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line).

        Args:
            x: x coordinate.
            y: y coordinate.

        Returns:
            True when ``x`` or ``y`` is a multiple of 100.
        """
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def is_straight(a: Sequence[int], b: Sequence[int]) -> bool:
        """Return True if two points are aligned horizontally or vertically.

        Args:
            a: First point.
            b: Second point.

        Returns:
            True if the points share an x or a y coordinate.
        """
        return a[0] == b[0] or a[1] == b[1]

    @staticmethod
    def next_position(x: int, y: int, tx: int, ty: int, speed: int) -> Point:
        """Compute the position after one tick of movement toward a target.

        Horizontal movement has priority (along the current street). When the
        x coordinate matches the target, the rider moves vertically, which
        covers the "directly above or below" special case.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            speed: Maximum distance to move this tick (units/tick).

        Returns:
            The new ``(x, y)`` position. Never overshoots the target.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        if x != tx:
            step = min(speed, abs(tx - x))
            return (x + step if tx > x else x - step), y
        if y != ty:
            step = min(speed, abs(ty - y))
            return x, (y + step if ty > y else y - step)
        return x, y

    @staticmethod
    def plan_route(start: Point, stops: Sequence[Point]) -> List[Point]:
        """Build a street-following route through the given stops in order.

        Each leg is an L-shaped path: horizontal first, then vertical.

        Args:
            start: Starting point.
            stops: Ordered list of destination points.

        Returns:
            List of waypoints beginning with ``start``, including corners.
        """
        route: List[Point] = [(int(start[0]), int(start[1]))]
        current = route[0]
        for stop in stops:
            target = (int(stop[0]), int(stop[1]))
            corner = (target[0], current[1])
            if corner != current and corner != target:
                route.append(corner)
            if target != route[-1]:
                route.append(target)
            current = target
        return route

    @staticmethod
    def route_length(points: Sequence[Point]) -> int:
        """Return the total street length along a list of waypoints.

        Args:
            points: Ordered waypoints.

        Returns:
            Sum of Manhattan distances between consecutive points.
        """
        return sum(manhattan(points[i], points[i + 1]) for i in range(len(points) - 1))

    @staticmethod
    def estimate_ticks(distance: int, speed: int) -> int:
        """Estimate the number of ticks needed to travel a distance.

        Args:
            distance: Distance in units.
            speed: Speed in units per tick.

        Returns:
            The ceiling of ``distance / speed``.

        Raises:
            ValueError: If ``speed`` is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        return int(math.ceil(distance / speed))
