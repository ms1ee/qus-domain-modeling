"""Grid-based path planning for riders moving along city streets.

The map is 800x800 units divided into 8x8 cells of 100x100 units.  Streets
run along the grid lines (points whose x or y coordinate is a multiple of
100).  Riders always travel along streets, make right-angle turns at grid
intersections and move in straight lines between them.
"""

import math
from typing import List, Sequence, Tuple

GRID_SIZE = 100
MAP_MAX = 800

Point = Tuple[int, int]


def _sign(value: int) -> int:
    """Return -1, 0 or 1 depending on the sign of ``value``."""
    return (value > 0) - (value < 0)


class PathPlanner:
    """Pathfinding logic for rider movement and route visualisation."""

    @staticmethod
    def is_street(x: int, y: int) -> bool:
        """Return True if the point lies on a street (a grid line).

        Args:
            x: Horizontal coordinate.
            y: Vertical coordinate.
        """
        return x % GRID_SIZE == 0 or y % GRID_SIZE == 0

    @staticmethod
    def is_intersection(x: int, y: int) -> bool:
        """Return True if the point is a grid intersection.

        Args:
            x: Horizontal coordinate.
            y: Vertical coordinate.
        """
        return x % GRID_SIZE == 0 and y % GRID_SIZE == 0

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points.

        Args:
            a: First point ``(x, y)``.
            b: Second point ``(x, y)``.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def next_position(x: int, y: int, tx: int, ty: int, speed: int) -> Point:
        """Compute the position reached after moving up to ``speed`` units.

        Movement rules, in priority order:
          1. If already in the target column, move vertically towards the
             target (the column is a street because targets are intersections).
          2. If on a horizontal street, move horizontally towards the target.
          3. Otherwise (mid-block on a vertical street, or off-street), move
             vertically to the next grid line in the direction of the target.

        A movement of a single tick may turn at intersections, but never
        leaves the street network.

        Args:
            x: Current horizontal coordinate.
            y: Current vertical coordinate.
            tx: Target horizontal coordinate (a grid line).
            ty: Target vertical coordinate (a grid line).
            speed: Maximum distance that may be travelled in one tick.

        Returns:
            The new ``(x, y)`` position.
        """
        remaining = speed
        while remaining > 0 and (x, y) != (tx, ty):
            if x == tx:
                direction = _sign(ty - y)
                step = min(remaining, abs(ty - y))
                y += direction * step
            elif y % GRID_SIZE == 0:
                direction = _sign(tx - x)
                step = min(remaining, abs(tx - x))
                x += direction * step
            else:
                direction = _sign(ty - y)
                if direction > 0:
                    line = (y // GRID_SIZE + 1) * GRID_SIZE
                else:
                    line = (y // GRID_SIZE) * GRID_SIZE
                step = min(remaining, abs(line - y))
                y += direction * step
            remaining -= step
        return x, y

    @classmethod
    def route_length(cls, start: Point, stops: Sequence[Point]) -> int:
        """Return the total street distance visiting ``stops`` in order.

        Args:
            start: Starting point.
            stops: Ordered list of destinations.
        """
        total = 0
        current = start
        for stop in stops:
            total += cls.manhattan(current, stop)
            current = stop
        return total

    @classmethod
    def trace_route(
        cls, start: Point, stops: Sequence[Point], step: int = 50
    ) -> List[Point]:
        """Return every sampled point along a multi-stop street route.

        The route is sampled every ``step`` units so that it can be drawn
        on the ASCII map as a connected line.

        Args:
            start: Starting point.
            stops: Ordered destinations, e.g. ``[restaurant, customer]``.
            step: Sampling distance in units.

        Returns:
            List of points, starting with ``start``.
        """
        points: List[Point] = [start]
        current = start
        max_iterations = 100000
        for stop in stops:
            iterations = 0
            while current != stop and iterations < max_iterations:
                current = cls.next_position(
                    current[0], current[1], stop[0], stop[1], step
                )
                points.append(current)
                iterations += 1
        return points

    @staticmethod
    def estimate_ticks(distance: int, speed: int) -> int:
        """Return the number of ticks needed to cover ``distance``.

        Args:
            distance: Distance in units.
            speed: Speed in units per tick.
        """
        if speed <= 0:
            return 0
        return math.ceil(distance / speed)
