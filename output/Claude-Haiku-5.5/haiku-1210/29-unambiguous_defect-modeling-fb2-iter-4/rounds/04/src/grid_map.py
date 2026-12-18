"""Coordinate system and grid map for the 800x800 dispatch area."""

import random

from config import CELL_SIZE, HALF_CELL, LATTICE_STEP, MAP_SIZE


def clamp(value, low, high):
    """Clamp an integer-convertible value to the inclusive range [low, high].

    Args:
        value: Value to clamp.
        low: Lower bound.
        high: Upper bound.

    Returns:
        int: The clamped integer.
    """
    return max(low, min(high, int(value)))


def to_cell_center(x, y):
    """Convert arbitrary input coordinates to the centre of their grid cell.

    Coordinates are first clamped into the map (0..799 so that the last
    cell is addressable), then ``center = (grid // 100) * 100 + 50``.

    Args:
        x: Input x coordinate.
        y: Input y coordinate.

    Returns:
        tuple[int, int]: Cell-centre coordinates.
    """
    gx = clamp(x, 0, MAP_SIZE - 1)
    gy = clamp(y, 0, MAP_SIZE - 1)
    center_x = (gx // CELL_SIZE) * CELL_SIZE + HALF_CELL
    center_y = (gy // CELL_SIZE) * CELL_SIZE + HALF_CELL
    return center_x, center_y


def manhattan(a, b):
    """Return the Manhattan distance between two points.

    Args:
        a: Point ``(x, y)``.
        b: Point ``(x, y)``.

    Returns:
        int: ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def is_cell_center_point(x, y):
    """Return True when ``(x, y)`` is a cell centre (restaurant/customer spot).

    Args:
        x: x coordinate.
        y: y coordinate.

    Returns:
        bool: Whether the point is a cell centre.
    """
    return x % CELL_SIZE == HALF_CELL and y % CELL_SIZE == HALF_CELL


class GridMap:
    """Rectangular map composed of square cells separated by streets.

    Streets are the lines where x or y is a multiple of the cell size.
    """

    def __init__(self, width=MAP_SIZE, height=MAP_SIZE, cell_size=CELL_SIZE):
        """Create a grid map.

        Args:
            width: Map width in units.
            height: Map height in units.
            cell_size: Edge length of one grid cell in units.

        Raises:
            ValueError: If any dimension is not positive.
        """
        if width <= 0 or height <= 0 or cell_size <= 0:
            raise ValueError("Grid dimensions must be positive.")
        self.width = width
        self.height = height
        self.cell_size = cell_size
        self.cols = width // cell_size
        self.rows = height // cell_size
        self._road_points = self._build_road_points()

    def _build_road_points(self):
        """Enumerate every street intersection/segment point on the lattice.

        Returns:
            list[tuple[int, int]]: Lattice points lying on a street.
        """
        points = []
        for x in range(0, self.width + 1, LATTICE_STEP):
            for y in range(0, self.height + 1, LATTICE_STEP):
                if self.is_road(x, y):
                    points.append((x, y))
        return points

    def is_in_bounds(self, x, y):
        """Return True when the point lies inside the map (inclusive edges).

        Args:
            x: x coordinate.
            y: y coordinate.

        Returns:
            bool: In-bounds flag.
        """
        return 0 <= x <= self.width and 0 <= y <= self.height

    def is_road(self, x, y):
        """Return True when the point lies on a street.

        Args:
            x: x coordinate.
            y: y coordinate.

        Returns:
            bool: True if inside the map and on a grid line.
        """
        if not self.is_in_bounds(x, y):
            return False
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_cell_center(self, x, y):
        """Return True when the point is a restaurant/customer cell centre.

        Args:
            x: x coordinate.
            y: y coordinate.

        Returns:
            bool: Cell-centre flag.
        """
        return is_cell_center_point(x, y)

    def road_points(self):
        """Return a copy of all road lattice points.

        Returns:
            list[tuple[int, int]]: Road points on the 50-unit lattice.
        """
        return list(self._road_points)

    def random_road_point(self, rng=None):
        """Pick a random road point, used to place riders.

        Args:
            rng: Optional random generator (defaults to the ``random`` module).

        Returns:
            tuple[int, int]: A road point.
        """
        generator = rng or random
        return generator.choice(self._road_points)
