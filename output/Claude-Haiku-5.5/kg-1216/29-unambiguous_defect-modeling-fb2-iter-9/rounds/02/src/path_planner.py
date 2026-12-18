"""Grid-based path planning on the 800x800 street map.

Streets are the grid lines where the x or y coordinate is a multiple of the
cell size. Intersections (both coordinates multiples of the cell size) are
the restaurant and customer locations. Points strictly inside a city block
(neither coordinate on a grid line) are cell centers; a rider leaving such a
point first travels to the nearest street in the direction of its target, and
after that every movement is axis aligned and stays on a street.
"""

from dataclasses import dataclass, field
from typing import List, Sequence, Tuple

from config import CELL_SIZE, MAP_SIZE

Point = Tuple[int, int]


@dataclass
class Route:
    """A piecewise axis-aligned route made of waypoints.

    Attributes:
        waypoints: Ordered list of (x, y) points the route passes through.
        total_length: Total Manhattan length of the route in units.
    """

    waypoints: List[Point] = field(default_factory=list)
    total_length: int = 0


class PathPlanner:
    """Computes street-following routes and per-tick movement steps."""

    def __init__(self, grid_size: int = MAP_SIZE, cell_size: int = CELL_SIZE) -> None:
        """Create a planner for a square map.

        Args:
            grid_size: Map width/height in units.
            cell_size: Size of one grid cell in units.

        Raises:
            ValueError: If the sizes are not positive or not compatible.
        """
        if grid_size <= 0 or cell_size <= 0 or grid_size % cell_size != 0:
            raise ValueError("grid_size must be a positive multiple of cell_size")
        self.grid_size = grid_size
        self.cell_size = cell_size

    @staticmethod
    def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
        """Return the Manhattan distance between two points.

        Args:
            a: First point as (x, y).
            b: Second point as (x, y).

        Returns:
            The sum of the absolute coordinate differences.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def snap_value(self, value: int) -> int:
        """Clamp a coordinate to the map and round it to the nearest cell line.

        Args:
            value: Raw coordinate value.

        Returns:
            A multiple of ``cell_size`` within ``[0, grid_size]``.
        """
        clamped = max(0, min(self.grid_size, int(value)))
        snapped = ((clamped + self.cell_size // 2) // self.cell_size) * self.cell_size
        return min(self.grid_size, max(0, snapped))

    def snap_point(self, x: int, y: int) -> Point:
        """Snap both coordinates of a point to the nearest intersection.

        Args:
            x: Raw x coordinate.
            y: Raw y coordinate.

        Returns:
            The adjusted (x, y) intersection.
        """
        return self.snap_value(x), self.snap_value(y)

    def is_within_map(self, x: int, y: int) -> bool:
        """Return True if the point lies inside the map bounds."""
        return 0 <= x <= self.grid_size and 0 <= y <= self.grid_size

    def is_street(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line) inside the map.

        Args:
            x: x coordinate.
            y: y coordinate.
        """
        if not self.is_within_map(x, y):
            return False
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_block_interior(self, x: int, y: int) -> bool:
        """Return True if the point is a cell center (not on any street)."""
        return x % self.cell_size != 0 and y % self.cell_size != 0

    def _block_exit_y(self, y: int, target_y: int) -> int:
        """Return the nearest horizontal street above or below ``y`` toward ``target_y``.

        Args:
            y: Current y coordinate inside a block.
            target_y: Target y coordinate (a street line).

        Returns:
            The y coordinate of the street reached by moving vertically.
        """
        if target_y > y:
            return (y // self.cell_size + 1) * self.cell_size
        return (y // self.cell_size) * self.cell_size

    def plan_route(self, start: Sequence[int], goal: Sequence[int]) -> Route:
        """Plan a route from ``start`` to ``goal`` along streets.

        If the start lies inside a block it first travels to the street in
        the direction of the goal. Afterwards a single right-angle turn is
        made when needed; a rider directly above or below the goal moves in a
        straight line.

        Args:
            start: Starting point (street or block cell center).
            goal: Destination point on a street.

        Returns:
            A Route with waypoints and total length.

        Raises:
            ValueError: If a point is outside the map or the goal is not on a street.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if not self.is_within_map(*start):
            raise ValueError(f"point {start} is outside the map")
        if not self.is_street(*goal):
            raise ValueError(f"point {goal} is not on a street")
        if start == goal:
            return Route(waypoints=[start], total_length=0)

        waypoints: List[Point] = [start]
        current = start
        if self.is_block_interior(*current):
            current = (current[0], self._block_exit_y(current[1], goal[1]))
            waypoints.append(current)
        if current[0] != goal[0] and current[1] != goal[1]:
            if self._horizontal_first(current):
                corner = (goal[0], current[1])
            else:
                corner = (current[0], goal[1])
            if corner != current:
                waypoints.append(corner)
        if waypoints[-1] != goal:
            waypoints.append(goal)
        length = sum(self.manhattan(a, b) for a, b in zip(waypoints, waypoints[1:]))
        return Route(waypoints=waypoints, total_length=length)

    def plan_multi(self, points: Sequence[Sequence[int]]) -> Route:
        """Plan a continuous route through several destinations in order.

        Args:
            points: Ordered list of points. The first is the start.

        Returns:
            A Route covering all legs.

        Raises:
            ValueError: If ``points`` is empty or contains invalid points.
        """
        if not points:
            raise ValueError("at least one point is required")
        waypoints: List[Point] = [(int(points[0][0]), int(points[0][1]))]
        total = 0
        for nxt in points[1:]:
            leg = self.plan_route(waypoints[-1], nxt)
            waypoints.extend(leg.waypoints[1:])
            total += leg.total_length
        return Route(waypoints=waypoints, total_length=total)

    def next_position(self, current: Sequence[int], target: Sequence[int], speed: int) -> Point:
        """Compute the position after moving up to ``speed`` units toward a target.

        A rider inside a block first moves vertically to the nearest street in
        the direction of the target. On a street, horizontal movement is used
        first when on a horizontal street, otherwise vertical first. A rider
        directly above or below the target moves in a straight line.

        Args:
            current: Current (x, y) position.
            target: Target (x, y) position on a street.
            speed: Maximum Manhattan distance to travel this tick.

        Returns:
            The new (x, y) position. It equals ``target`` once it is reached.
        """
        x, y = int(current[0]), int(current[1])
        tx, ty = int(target[0]), int(target[1])
        budget = max(0, int(speed))

        if budget > 0 and self.is_block_interior(x, y) and ty != y:
            boundary = self._block_exit_y(y, ty)
            step = min(abs(boundary - y), budget)
            y += step if boundary > y else -step
            budget -= step

        horizontal_first = y % self.cell_size == 0
        legs = ("h", "v") if horizontal_first else ("v", "h")
        for leg in legs:
            if budget <= 0:
                break
            if leg == "h" and x != tx:
                step = min(abs(tx - x), budget)
                x += step if tx > x else -step
                budget -= step
            elif leg == "v" and y != ty:
                step = min(abs(ty - y), budget)
                y += step if ty > y else -step
                budget -= step
        return x, y

    def _horizontal_first(self, point: Point) -> bool:
        """Return True if a rider at ``point`` should turn horizontal first."""
        return point[1] % self.cell_size == 0
