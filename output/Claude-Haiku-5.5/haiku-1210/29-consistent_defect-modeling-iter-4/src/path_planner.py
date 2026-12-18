"""Grid-based path planning that prioritises travel along streets.

The map is 800x800 units divided into 8x8 cells of 100x100 units. Streets lie
on the grid lines (x or y is a multiple of 100). Routes are built from
right-angle legs: a horizontal move along the current street followed by a
vertical move (or the reverse for straight-line cases).
"""

import math
from typing import List, Tuple

Point = Tuple[int, int]
DEFAULT_SPEED = 20


class Route:
    """A planned route made of waypoints and an estimated travel time.

    Attributes:
        waypoints: Ordered list of (x, y) points, including the start point.
        total_time: Estimated number of ticks needed to traverse the route.
    """

    def __init__(self, waypoints: List[Point], total_time: int) -> None:
        """Create a route.

        Args:
            waypoints: Ordered points the route passes through.
            total_time: Estimated travel time in ticks.
        """
        self.waypoints = waypoints
        self.total_time = total_time


class PathPlanner:
    """Computes street-based paths and single-step movement on the grid."""

    def __init__(self, grid_size: int = 8, cell_size: int = 100) -> None:
        """Create a planner for a square grid.

        Args:
            grid_size: Number of cells per side (8 by default).
            cell_size: Size of one cell in map units (100 by default).
        """
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.map_size = grid_size * cell_size

    def is_street(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line).

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_point(self, x: int, y: int) -> bool:
        """Return True if the point is a restaurant/customer location.

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return x % self.cell_size == 0 and y % self.cell_size == 0

    @staticmethod
    def next_step(current: Point, target: Point, speed: int) -> Point:
        """Compute the position after one tick of movement.

        Horizontal movement is preferred; once the rider shares the target's
        x coordinate (directly above or below the target) it moves straight
        along the vertical street. The rider never moves past the target.

        Args:
            current: Current (x, y) position.
            target: Destination (x, y) position.
            speed: Maximum distance covered in one tick.

        Returns:
            The new (x, y) position.

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        cx, cy = current
        tx, ty = target
        if cx != tx:
            dx = tx - cx
            step = min(speed, abs(dx))
            return (cx + step if dx > 0 else cx - step, cy)
        if cy != ty:
            dy = ty - cy
            step = min(speed, abs(dy))
            return (cx, cy + step if dy > 0 else cy - step)
        return (cx, cy)

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def plan_leg(self, start: Point, target: Point) -> List[Point]:
        """Build a right-angle path from ``start`` to ``target``.

        The path moves horizontally along the street at ``start.y`` and then
        vertically along the street at ``target.x``.

        Args:
            start: Starting point.
            target: Destination point.

        Returns:
            List of waypoints including both endpoints.
        """
        if start == target:
            return [start]
        corner = (target[0], start[1])
        points = [start]
        if corner != start and corner != target:
            points.append(corner)
        points.append(target)
        return points

    def plan(self, start: Point, target: Point, speed: int = DEFAULT_SPEED) -> Route:
        """Plan a single-destination route.

        Args:
            start: Starting point.
            target: Destination point.
            speed: Rider speed in units per tick.

        Returns:
            A Route with waypoints and estimated time in ticks.
        """
        waypoints = self.plan_leg(start, target)
        distance = sum(
            self.manhattan(waypoints[i], waypoints[i + 1])
            for i in range(len(waypoints) - 1)
        )
        return Route(waypoints, self._ticks_for(distance, speed))

    def plan_multi(
        self, start: Point, stops: List[Point], speed: int = DEFAULT_SPEED
    ) -> Route:
        """Plan one continuous route through several stops in order.

        Used for the restaurant-then-customer path. Riders move independently
        along streets, so no mutual blocking occurs and deadlocks cannot form.

        Args:
            start: Starting point (the rider's position).
            stops: Ordered list of destinations.
            speed: Rider speed in units per tick.

        Returns:
            A Route covering all stops.
        """
        current = start
        waypoints: List[Point] = [start]
        distance = 0
        for stop in stops:
            leg = self.plan_leg(current, stop)
            waypoints.extend(leg[1:])
            distance += self.manhattan(current, stop)
            current = stop
        return Route(waypoints, self._ticks_for(distance, speed))

    @staticmethod
    def _ticks_for(distance: int, speed: int) -> int:
        """Convert a distance into a whole number of ticks."""
        if speed <= 0:
            raise ValueError("speed must be positive")
        return int(math.ceil(distance / speed))
