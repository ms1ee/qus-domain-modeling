"""Grid geometry for the 800x800 dispatch map.

The map is divided into an 8x8 grid of 100x100 cells. Points at integer
hundreds are streets (grid lines). Order locations are snapped to the
centre of their cell using ``center_x = (grid_x // 100) * 100 + 50``.
"""

from typing import Tuple

MAP_SIZE = 800
CELL_SIZE = 100


def validate_coordinate(value: int, name: str = "coordinate") -> int:
    """Validate that ``value`` is an integer within the map range 0-800.

    Args:
        value: Coordinate to validate.
        name: Human readable name used in error messages.

    Returns:
        The validated coordinate.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"{name} {value} is out of range 0-{MAP_SIZE}")
    return value


class GridMap:
    """Describes the street grid and provides coordinate conversions.

    Attributes:
        width: Map width in units.
        height: Map height in units.
        cell_size: Size of one grid cell in units.
        columns: Number of cell columns.
        rows: Number of cell rows.
    """

    def __init__(self, width: int = MAP_SIZE, height: int = MAP_SIZE,
                 cell_size: int = CELL_SIZE) -> None:
        """Create a grid map.

        Args:
            width: Map width in units.
            height: Map height in units.
            cell_size: Size of one cell in units.

        Raises:
            ValueError: If any dimension is not positive.
        """
        if width <= 0 or height <= 0 or cell_size <= 0:
            raise ValueError("grid dimensions must be positive")
        self.width = width
        self.height = height
        self.cell_size = cell_size
        self.columns = width // cell_size
        self.rows = height // cell_size

    def contains(self, x: int, y: int) -> bool:
        """Return True if (x, y) lies inside the map bounds."""
        return 0 <= x <= self.width and 0 <= y <= self.height

    def is_street(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line)."""
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def nearest_street(self, value: int) -> int:
        """Return the grid line closest to ``value``, clamped to the map.

        Args:
            value: A single coordinate (x or y).

        Returns:
            A multiple of ``cell_size`` between 0 and ``width``.
        """
        street = ((value + self.cell_size // 2) // self.cell_size) * self.cell_size
        return max(0, min(self.width, street))

    def cell_index(self, value: int) -> int:
        """Return the zero-based cell index containing ``value``.

        Values at the far boundary (800) are assigned to the last cell.
        """
        return min(max(value, 0) // self.cell_size, self.columns - 1)

    def cell_center(self, value: int) -> int:
        """Return the centre coordinate of the cell containing ``value``."""
        return self.cell_index(value) * self.cell_size + self.cell_size // 2

    def cell_of(self, x: int, y: int) -> Tuple[int, int]:
        """Return the (column, row) of the cell containing (x, y)."""
        return self.cell_index(x), self.cell_index(y)

    def center_point(self, x: int, y: int) -> Tuple[int, int]:
        """Return the centre point of the cell containing (x, y)."""
        return self.cell_center(x), self.cell_center(y)


DEFAULT_GRID = GridMap()


def snap_to_cell_center(x: int, y: int) -> Tuple[int, int]:
    """Snap a coordinate pair to the centre of its grid cell.

    Args:
        x: X coordinate (0-800).
        y: Y coordinate (0-800).

    Returns:
        ``(center_x, center_y)`` of the containing cell.
    """
    return DEFAULT_GRID.center_point(x, y)
