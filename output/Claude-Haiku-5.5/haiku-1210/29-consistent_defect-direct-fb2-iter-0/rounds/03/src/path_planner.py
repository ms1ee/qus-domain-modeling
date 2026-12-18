"""Grid-based path planning for riders.

The map is an 8x8 grid of 100x100 cells (800x800 units). Every grid line is a
street. Riders move along streets: horizontally along a horizontal street
first, then vertically along a vertical street (right-angle turns). Special
cases such as a target directly above or below the rider are handled with a
straight-line move. A rider that starts off the street network (for example at
a cell center such as (450, 450)) first moves to the nearest horizontal street.
"""

import math
from typing import List, Sequence, Tuple

Point = Tuple[int, int]

CELL_SIZE = 100
MAP_SIZE = 800


class PathPlanner:
    """Computes single-tick moves and multi-leg routes on the street grid."""

    def __init__(self, cell_size: int = CELL_SIZE, map_size: int = MAP_SIZE) -> None:
        """Create a planner.

        Args:
            cell_size: Edge length of one grid cell in map units.
            map_size: Total map edge length in map units.
        """
        if cell_size <= 0 or map_size <= 0:
            raise ValueError("cell_size and map_size must be positive.")
        self.cell_size = cell_size
        self.map_size = map_size

    def is_on_street(self, point: Point) -> bool:
        """Return True if ``point`` lies on a grid line (a street)."""
        x, y = point
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def _nearest_line(self, value: int) -> int:
        """Return the grid line closest to ``value`` (ties round up), clamped to the map."""
        half = self.cell_size // 2
        line = ((value + half) // self.cell_size) * self.cell_size
        return max(0, min(line, self.map_size))

    @staticmethod
    def _step_toward(current: int, target: int, speed: int) -> int:
        """Advance ``current`` toward ``target`` by at most ``speed`` units."""
        delta = target - current
        if delta == 0:
            return current
        step = min(speed, abs(delta))
        return current + step if delta > 0 else current - step

    def next_step(self, position: Point, target: Point, speed: int) -> Point:
        """Compute the position reached after one tick of movement.

        Movement rules:
            * Already at the target: stay.
            * Directly above/below the target (same x): move vertically.
            * On a horizontal street: move horizontally toward the target x.
            * On a vertical street: move vertically toward the target y.
            * Off every street: move toward the nearest horizontal street.

        Args:
            position: Current (x, y) position.
            target: Destination (x, y) position.
            speed: Maximum distance covered in one tick.

        Returns:
            The new (x, y) position after one tick.

        Raises:
            ValueError: If ``speed`` is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive.")
        x, y = position
        tx, ty = target
        if (x, y) == (tx, ty):
            return (x, y)

        # Special case: target is directly above or below.
        if x == tx:
            return (x, self._step_toward(y, ty, speed))

        on_horizontal = y % self.cell_size == 0
        on_vertical = x % self.cell_size == 0

        # Horizontal movement along a horizontal street.
        if on_horizontal:
            return (self._step_toward(x, tx, speed), y)

        # Vertical movement along a vertical street.
        if on_vertical:
            return (x, self._step_toward(y, ty, speed))

        # Off the street network: head for the nearest horizontal street.
        line = self._nearest_line(y)
        return (x, self._step_toward(y, line, speed))

    @staticmethod
    def manhattan_route(start: Point, end: Point) -> List[Point]:
        """Return a right-angle route (horizontal first, then vertical).

        Args:
            start: Starting point.
            end: Destination point.

        Returns:
            List of corner points including both endpoints.
        """
        sx, sy = start
        ex, ey = end
        if start == end:
            return [start]
        if sx == ex or sy == ey:
            return [start, end]
        return [start, (ex, sy), end]

    def build_route(self, start: Point, stops: Sequence[Point]) -> List[Point]:
        """Build a continuous route visiting ``stops`` in the given order.

        Args:
            start: Starting point (e.g. the rider's current position).
            stops: Ordered destinations (e.g. restaurant then customer).

        Returns:
            Concatenated list of corner points.
        """
        route: List[Point] = [start]
        current = start
        for stop in stops:
            leg = self.manhattan_route(current, stop)
            route.extend(leg[1:])
            current = stop
        return route

    @staticmethod
    def route_length(route: Sequence[Point]) -> int:
        """Return the total Manhattan length of a route in map units."""
        total = 0
        for a, b in zip(route, route[1:]):
            total += abs(b[0] - a[0]) + abs(b[1] - a[1])
        return total

    @staticmethod
    def estimate_ticks(route: Sequence[Point], speed: int) -> int:
        """Estimate the number of ticks needed to travel ``route``.

        Args:
            route: Corner points of the route.
            speed: Rider speed in units per tick.

        Returns:
            Estimated tick count (each leg rounded up separately).
        """
        if speed <= 0:
            raise ValueError("speed must be positive.")
        ticks = 0
        for a, b in zip(route, route[1:]):
            distance = abs(b[0] - a[0]) + abs(b[1] - a[1])
            ticks += math.ceil(distance / speed)
        return ticks

    @staticmethod
    def optimize_stop_order(start: Point, stops: Sequence[Point]) -> List[Point]:
        """Order multiple destinations greedily by nearest Manhattan distance.

        Args:
            start: Starting point.
            stops: Unordered destinations.

        Returns:
            The destinations in a visiting order that is greedily shortest.
        """
        remaining = list(stops)
        ordered: List[Point] = []
        current = start
        while remaining:
            nearest = min(
                remaining,
                key=lambda p: abs(p[0] - current[0]) + abs(p[1] - current[1]),
            )
            ordered.append(nearest)
            remaining.remove(nearest)
            current = nearest
        return ordered
