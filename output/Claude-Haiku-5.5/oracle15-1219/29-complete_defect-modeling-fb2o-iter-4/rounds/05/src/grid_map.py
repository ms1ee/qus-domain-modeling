"""Grid map model: an 8x8 grid representing an 800x800 coordinate system.

Each cell is 100x100 units. Cells whose column index or row index is even are
treated as street cells; the remaining cells are blocks.
"""

from dataclasses import dataclass

import config


@dataclass
class GridCell:
    """A single cell of the grid map.

    Attributes:
        grid_x: Column index (0-7).
        grid_y: Row index (0-7).
        is_street: True if the cell lies on a street.
    """

    grid_x: int
    grid_y: int
    is_street: bool


def validate_coordinate(value, name="coordinate"):
    """Validate a single integer coordinate in the range 0-800.

    Args:
        value: Value to validate.
        name: Label used in error messages.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if not config.COORD_MIN <= value <= config.COORD_MAX:
        raise ValueError(
            f"{name} {value} is out of range "
            f"{config.COORD_MIN}-{config.COORD_MAX}"
        )
    return value


def validate_point(point, name="point"):
    """Validate an ``(x, y)`` pair.

    Args:
        point: Sequence of exactly two integers.
        name: Label used in error messages.

    Returns:
        Tuple ``(x, y)`` of validated integers.

    Raises:
        ValueError: If the structure or values are invalid.
    """
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError(f"{name} must contain exactly two coordinates")
    return validate_coordinate(x, f"{name} x"), validate_coordinate(y, f"{name} y")


class GridMap:
    """8x8 grid of :class:`GridCell` objects with coordinate conversion helpers."""

    def __init__(self):
        """Create the grid with street/block classification."""
        self.width = config.GRID_SIZE
        self.height = config.GRID_SIZE
        self.cell_size = config.CELL_SIZE
        self.cells = [
            [
                GridCell(gx, gy, gx % 2 == 0 or gy % 2 == 0)
                for gy in range(self.height)
            ]
            for gx in range(self.width)
        ]

    def to_grid(self, x, y):
        """Convert a coordinate to grid indices, clamping the 800 edge into the last cell.

        Args:
            x: X coordinate (0-800).
            y: Y coordinate (0-800).

        Returns:
            Tuple ``(grid_x, grid_y)``.
        """
        gx = min(max(int(x) // self.cell_size, 0), self.width - 1)
        gy = min(max(int(y) // self.cell_size, 0), self.height - 1)
        return gx, gy

    def center_of(self, grid_x, grid_y):
        """Return the center point of a grid cell.

        Implements ``center = (grid // 100) * 100 + 50`` per axis.

        Args:
            grid_x: Column index.
            grid_y: Row index.

        Returns:
            Tuple ``(center_x, center_y)``.
        """
        half = self.cell_size // 2
        return grid_x * self.cell_size + half, grid_y * self.cell_size + half

    def snap(self, x, y):
        """Convert an input coordinate to the center of its grid cell.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            Tuple of cell-center coordinates.
        """
        return self.center_of(*self.to_grid(x, y))

    def cell(self, grid_x, grid_y):
        """Return the :class:`GridCell` at the given indices."""
        return self.cells[grid_x][grid_y]

    def is_street(self, grid_x, grid_y):
        """Return True if the given cell is a street cell."""
        return self.cells[grid_x][grid_y].is_street

    def all_cells(self):
        """Return a flat list of all 64 cells."""
        return [cell for column in self.cells for cell in column]
