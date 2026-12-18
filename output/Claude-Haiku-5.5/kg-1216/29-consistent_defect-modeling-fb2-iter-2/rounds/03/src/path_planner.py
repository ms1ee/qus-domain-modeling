"""Grid-based path planning for riders.

The city is an 8x8 grid of 100x100 unit cells (an 800x800 coordinate system).
Streets run along the lines whose x or y coordinate is a multiple of 100.
Riders always travel along streets, making right-angle turns at intersections.
Restaurant and customer locations are intersections (points whose coordinates
are both multiples of 100).
"""

from typing import List, Sequence, Tuple

Point = Tuple[int, int]

CELL_SIZE = 100
GRID_SIZE = 8
MAP_SIZE = GRID_SIZE * CELL_SIZE  # 800


class GridMap:
    """Geometry of the 800x800 map divided into 100x100 cells.

    Attributes:
        map_size: Side length of the map in units.
        cell_size: Side length of one grid cell in units.
        grid_dimension: Number of cells per side (8).
    """

    def __init__(self, map_size: int = MAP_SIZE, cell_size: int = CELL_SIZE) -> None:
        self.map_size = map_size
        self.cell_size = cell_size
        self.grid_dimension = map_size // cell_size

    def is_valid_point(self, x: int, y: int) -> bool:
        """Return True if (x, y) lies inside the map bounds."""
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_street(self, x: int, y: int) -> bool:
        """Return True if (x, y) lies on a street (a grid line)."""
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def cell_of(self, x: int, y: int) -> Tuple[int, int]:
        """Return the (column, row) index of the cell containing (x, y)."""
        col = min(x // self.cell_size, self.grid_dimension - 1)
        row = min(y // self.cell_size, self.grid_dimension - 1)
        return col, row

    def cell_center(self, value: int) -> int:
        """Return the center coordinate of the cell containing ``value``.

        Implements ``center = (value // 100) * 100 + 50``.
        """
        return (value // self.cell_size) * self.cell_size + self.cell_size // 2


class PathPlanner:
    """Street-following path planner.

    Attributes:
        grid_size: Number of cells per side (8).
        cell_size: Side length of one cell in units (100).
        grid_map: Associated :class:`GridMap`.
    """

    def __init__(self, grid_size: int = GRID_SIZE, cell_size: int = CELL_SIZE) -> None:
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.grid_map = GridMap(grid_size * cell_size, cell_size)

    def is_on_street(self, x: int, y: int) -> bool:
        """Return True if the point is on a street."""
        return self.grid_map.is_street(x, y)

    @staticmethod
    def next_position(x: int, y: int, tx: int, ty: int, speed: int) -> Point:
        """Compute the position reached after one tick of movement.

        The rider prefers horizontal movement while on an east-west street and
        vertical movement while on a north-south street. Because the target is
        an intersection, the rider reaches it by following streets only. A
        rider that is directly above or below the target simply moves along the
        vertical street. A rider found off the street network first returns to
        the nearest vertical street.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            speed: Maximum distance covered in one tick.

        Returns:
            The new (x, y) position. It never overshoots the target.
        """
        cell = CELL_SIZE
        if (x, y) == (tx, ty) or speed <= 0:
            return x, y

        # Off-street safety net: rejoin the nearest vertical street.
        if x % cell and y % cell:
            nearest = ((x + cell // 2) // cell) * cell
            dx = nearest - x
            step = min(speed, abs(dx))
            return (x + step if dx > 0 else x - step), y

        # On an east-west street: travel horizontally toward the target column.
        if y % cell == 0 and x != tx:
            step = min(speed, abs(tx - x))
            return (x + step if tx > x else x - step), y

        # On a north-south street: travel vertically toward the target row.
        if x % cell == 0 and y != ty:
            step = min(speed, abs(ty - y))
            return x, (y + step if ty > y else y - step)

        return x, y

    @staticmethod
    def manhattan(a: Point, b: Point) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def estimate_ticks(self, start: Point, dest: Point, speed: int) -> int:
        """Estimate the number of ticks needed to travel along streets.

        Args:
            start: Starting point.
            dest: Destination point.
            speed: Rider speed in units per tick.

        Returns:
            The ceiling of the street distance divided by speed.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        distance = self.manhattan(start, dest)
        return (distance + speed - 1) // speed

    @staticmethod
    def _straight(a: Point, b: Point, step: int) -> List[Point]:
        """Sample an axis-aligned segment from ``a`` to ``b``."""
        ax, ay = a
        bx, by = b
        dx, dy = bx - ax, by - ay
        length = abs(dx) + abs(dy)
        sx = (dx > 0) - (dx < 0)
        sy = (dy > 0) - (dy < 0)
        points = [(ax + sx * d, ay + sy * d) for d in range(0, length, step)]
        points.append(b)
        return points

    def _segment(self, a: Point, b: Point, step: int) -> List[Point]:
        """Return sampled street points from ``a`` to ``b`` with one right-angle turn."""
        if a[1] % self.cell_size == 0:
            corner = (b[0], a[1])
        else:
            corner = (a[0], b[1])
        first = self._straight(a, corner, step)
        second = self._straight(corner, b, step)
        return first + second[1:]

    def route_through(self, stops: Sequence[Point], step: int = 50) -> List[Point]:
        """Build a continuous street route visiting several stops in order.

        This implements multi-destination path optimisation: the route from
        the rider to the restaurant and from the restaurant to the customer is
        produced as one connected polyline.

        Args:
            stops: Ordered list of points (start, restaurant, customer, ...).
            step: Sampling distance in units for the drawn route.

        Returns:
            A list of sampled points along the route.
        """
        if not stops:
            return []
        path: List[Point] = [tuple(stops[0])]
        current: Point = tuple(stops[0])
        for dest in stops[1:]:
            dest_point: Point = tuple(dest)
            path.extend(self._segment(current, dest_point, step)[1:])
            current = dest_point
        return path
