"""Grid and coordinate utilities for the 800x800 dispatch map.

The map is an 8x8 grid of 100x100 cells. Streets lie on the lines where x or y
is a multiple of 100. Points whose x and y are both multiples of 100 are
intersections, which serve as restaurant and customer locations.
"""

import random
from typing import Tuple

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = 8


class Location:
    """An integer coordinate on the map."""

    __slots__ = ("x", "y")

    def __init__(self, x: int, y: int) -> None:
        """Create a location at integer coordinates (x, y)."""
        self.x = int(x)
        self.y = int(y)

    def as_tuple(self) -> Tuple[int, int]:
        """Return the coordinate as an (x, y) tuple."""
        return (self.x, self.y)

    def __eq__(self, other: object) -> bool:
        """Compare two locations by their coordinates."""
        if not isinstance(other, Location):
            return NotImplemented
        return self.x == other.x and self.y == other.y

    def __repr__(self) -> str:
        """Return a debugging representation."""
        return f"Location({self.x}, {self.y})"


class Cell:
    """One 100x100 block of the 8x8 grid."""

    def __init__(self, grid_x: int, grid_y: int, cell_type: str = "block") -> None:
        """Create a cell with its grid index and type label."""
        self.grid_x = int(grid_x)
        self.grid_y = int(grid_y)
        self.cell_type = cell_type

    def __repr__(self) -> str:
        """Return a debugging representation."""
        return f"Cell({self.grid_x}, {self.grid_y}, {self.cell_type!r})"


class Grid:
    """The 8x8 cell grid covering the 800x800 coordinate system.

    Attributes:
        width: Number of cells horizontally.
        height: Number of cells vertically.
        cell_size: Edge length of one cell in map units.
        map_size: Edge length of the whole map in map units.
        cells: List of the 64 Cell objects.
    """

    def __init__(
        self,
        width: int = GRID_DIM,
        height: int = GRID_DIM,
        cell_size: int = CELL_SIZE,
        map_size: int = MAP_SIZE,
    ) -> None:
        """Build the grid and its cells."""
        self.width = width
        self.height = height
        self.cell_size = cell_size
        self.map_size = map_size
        self.cells = [
            Cell(i, j, "block") for j in range(height) for i in range(width)
        ]

    @staticmethod
    def is_road(x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line)."""
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def is_intersection(x: int, y: int) -> bool:
        """Return True if the point is a street intersection (location)."""
        return x % CELL_SIZE == 0 and y % CELL_SIZE == 0

    @staticmethod
    def in_bounds(x: int, y: int) -> bool:
        """Return True if the point lies within the 0-800 map range."""
        return 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE

    @staticmethod
    def snap_to_intersection(value: int) -> int:
        """Snap a single coordinate to the nearest multiple of 100 in range.

        Args:
            value: Raw coordinate value.

        Returns:
            The nearest hundred within 0..800.
        """
        snapped = int(round(value / CELL_SIZE)) * CELL_SIZE
        return min(MAP_SIZE, max(0, snapped))

    @staticmethod
    def cell_center(value: int) -> int:
        """Return the center of the cell containing a coordinate.

        Uses ``(value // 100) * 100 + 50``.
        """
        return (value // CELL_SIZE) * CELL_SIZE + CELL_SIZE // 2

    @staticmethod
    def random_intersection() -> Tuple[int, int]:
        """Return a random street intersection on the map.

        Returns:
            An (x, y) tuple where both x and y are multiples of 100.
        """
        steps = MAP_SIZE // CELL_SIZE
        return (random.randint(0, steps) * CELL_SIZE, random.randint(0, steps) * CELL_SIZE)

    @staticmethod
    def random_road_point() -> Tuple[int, int]:
        """Return a random integer point located on a street.

        Returns:
            An (x, y) tuple where either x or y is a multiple of 100.
        """
        street = random.randint(0, MAP_SIZE // CELL_SIZE) * CELL_SIZE
        position = random.randint(0, MAP_SIZE)
        if random.random() < 0.5:
            return (position, street)
        return (street, position)
