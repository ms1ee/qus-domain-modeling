"""Grid-based path planning for riders.

Movement rules:
    * Riders prefer to travel along streets (grid lines).
    * A rider that starts inside a cell (on no street) first moves to the
      nearest street in the direction of the target.
    * From an intersection, a rider moves horizontally toward the target
      column first, then vertically toward the target row (right-angle turn).
    * A rider already in the target column (directly above or below the
      target) moves straight along that street.
    * A rider in the middle of a vertical street first moves to the next
      horizontal street in the direction of the target, so it never leaves
      the road network.
"""

from typing import List, Sequence, Tuple

from grid_map import GridMap

Point = Tuple[int, int]


class PathPlanner:
    """Computes single-step movements and route polylines on the grid."""

    def __init__(self, grid_map: GridMap = None) -> None:
        """Create a planner bound to a grid map.

        Args:
            grid_map: Grid description; a default 8x8 map is used if omitted.
        """
        self.grid_map = grid_map if grid_map is not None else GridMap()
        self.grid_size = self.grid_map.grid_dimension
        self.cell = self.grid_map.cell_size

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points.

        Args:
            a: First point.
            b: Second point.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def _step_toward(current: int, target: int, speed: int) -> int:
        """Move a single coordinate toward ``target`` by at most ``speed``.

        Args:
            current: Current coordinate.
            target: Destination coordinate.
            speed: Maximum step size.

        Returns:
            The new coordinate (never overshoots the target).
        """
        if target > current:
            return current + min(speed, target - current)
        if target < current:
            return current - min(speed, current - target)
        return current

    def _next_grid_line(self, value: int, toward: int) -> int:
        """Return the nearest grid line beyond ``value`` in the direction of ``toward``.

        Only meaningful when ``value`` is not already on a grid line.

        Args:
            value: Current off-line coordinate.
            toward: Target coordinate giving the direction.
        """
        if toward > value:
            return (value // self.cell + 1) * self.cell
        return (value // self.cell) * self.cell

    def next_position(self, x: int, y: int, target_x: int, target_y: int,
                      speed: int) -> Tuple[int, int]:
        """Compute the rider's position after one tick of movement.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            target_x: Target X coordinate.
            target_y: Target Y coordinate.
            speed: Units the rider may move this tick.

        Returns:
            The new ``(x, y)`` position.

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        if (x, y) == (target_x, target_y):
            return x, y

        on_h_street = y % self.cell == 0
        on_v_street = x % self.cell == 0

        if not on_h_street and not on_v_street:
            # Inside a cell: reach the nearest street in the target's direction.
            if x != target_x:
                wx = self._next_grid_line(x, target_x)
                return self._step_toward(x, wx, speed), y
            wy = self._next_grid_line(y, target_y)
            return x, self._step_toward(y, wy, speed)

        if on_v_street and not on_h_street:
            # Mid vertical street.  Directly above/below target: go straight.
            if x == target_x:
                return x, self._step_toward(y, target_y, speed)
            wy = self._next_grid_line(y, target_y)
            return x, self._step_toward(y, wy, speed)

        if on_h_street and not on_v_street:
            # Mid horizontal street: continue horizontally toward target column.
            return self._step_toward(x, target_x, speed), y

        # At an intersection.
        if x != target_x:
            return self._step_toward(x, target_x, speed), y
        return x, self._step_toward(y, target_y, speed)

    def plan_route(self, start: Point, waypoints: Sequence[Point]) -> List[Point]:
        """Build a street-following polyline through the waypoints.

        Each leg moves horizontally first, then vertically.

        Args:
            start: Starting point.
            waypoints: Ordered destinations.

        Returns:
            List of corner and destination points, starting with ``start``.
        """
        points: List[Point] = [tuple(start)]
        current = points[0]
        for wx, wy in waypoints:
            corner = (wx, current[1])
            if corner != points[-1]:
                points.append(corner)
            target = (wx, wy)
            if target != points[-1]:
                points.append(target)
            current = target
        return points

    def route_length(self, points: Sequence[Point]) -> int:
        """Return the total street length of a polyline.

        Args:
            points: Polyline points.
        """
        return sum(self.manhattan(points[i], points[i + 1])
                   for i in range(len(points) - 1))
