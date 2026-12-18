"""Grid-based path planning for riders on the 8x8 street map.

The map is an 800x800 coordinate system divided into 8x8 cells of 100x100
units. Every point whose x or y coordinate is a multiple of 100 lies on a
street. Restaurants and customers sit on integer-hundred intersections.
Movement is always axis-aligned, horizontal first and then vertical, so a
rider never leaves the streets.
"""

import math
from typing import List, Sequence, Tuple

Point = Tuple[int, int]


class PathPlanner:
    """Computes street-following routes and per-tick movement steps.

    Attributes:
        grid_size: Number of cells along one side of the map (8).
        cell_size: Size of one cell in coordinate units (100).
        map_size: Total map side length in coordinate units (800).
    """

    def __init__(self, grid_size: int = 8, cell_size: int = 100) -> None:
        """Create a planner for a square grid.

        Args:
            grid_size: Number of cells per side.
            cell_size: Side length of one cell in units.
        """
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.map_size = grid_size * cell_size

    def is_in_bounds(self, x: int, y: int) -> bool:
        """Return True if the point lies inside the map (inclusive edges)."""
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_street(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street (a grid line)."""
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_intersection(self, x: int, y: int) -> bool:
        """Return True if the point is a grid intersection (restaurant/customer spot)."""
        return x % self.cell_size == 0 and y % self.cell_size == 0

    def next_position(self, x: int, y: int, tx: int, ty: int,
                      speed: int) -> Tuple[int, int, bool]:
        """Advance one tick toward a target along the streets.

        Horizontal movement is preferred. Once the x coordinate matches the
        target, vertical movement is used. This also covers the special case
        where the target is directly above or below the rider.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            speed: Maximum distance covered in one tick.

        Returns:
            A tuple ``(new_x, new_y, reached)``.

        Raises:
            ValueError: If ``speed`` is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be a positive integer")
        if x != tx:
            step = min(speed, abs(tx - x))
            nx = x + step if tx > x else x - step
            ny = y
        elif y != ty:
            step = min(speed, abs(ty - y))
            nx = x
            ny = y + step if ty > y else y - step
        else:
            return x, y, True
        return nx, ny, (nx, ny) == (tx, ty)

    def route_waypoints(self, start: Point, target: Point) -> List[Point]:
        """Return the street route from ``start`` to ``target``.

        The route is an L-shape: horizontal along the current street, then
        vertical onto the target street. Straight routes have no corner.

        Args:
            start: Starting point.
            target: Destination point.

        Returns:
            Ordered list of waypoints including both endpoints.
        """
        sx, sy = start
        tx, ty = target
        if sx == tx or sy == ty:
            return [(sx, sy), (tx, ty)] if (sx, sy) != (tx, ty) else [(sx, sy)]
        return [(sx, sy), (tx, sy), (tx, ty)]

    def plan_route(self, origin: Point, restaurant: Point,
                   customer: Point) -> List[Point]:
        """Build a multi-destination route: origin -> restaurant -> customer.

        Args:
            origin: Rider position.
            restaurant: Pickup point.
            customer: Delivery point.

        Returns:
            Ordered list of waypoints for the whole trip without duplicates.
        """
        first = self.route_waypoints(origin, restaurant)
        second = self.route_waypoints(restaurant, customer)
        return first + second[1:]

    @staticmethod
    def route_length(points: Sequence[Point]) -> float:
        """Return the total Manhattan length of a waypoint list."""
        total = 0.0
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            total += abs(bx - ax) + abs(by - ay)
        return total

    @staticmethod
    def estimate_ticks(distance: float, speed: int) -> int:
        """Return the number of ticks needed to cover ``distance``.

        Args:
            distance: Distance to cover in units.
            speed: Units covered per tick.

        Returns:
            Ceiling of distance / speed, or 0 when speed is not positive.
        """
        if speed <= 0:
            return 0
        return int(math.ceil(distance / speed))
