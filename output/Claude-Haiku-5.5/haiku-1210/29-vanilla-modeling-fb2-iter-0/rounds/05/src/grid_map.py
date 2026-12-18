"""Grid map definition for the 800x800 food delivery area.

The map is divided into an 8x8 grid of 100x100 unit cells. Lines whose
coordinate is a multiple of the cell size are streets. Restaurant and
customer locations are represented by the centre points of grid cells.
"""

from typing import Tuple

MAP_SIZE = 800
CELL_SIZE = 100


class GridMap:
    """Describes the geometry of the delivery grid and converts coordinates.

    Attributes:
        map_size: Width/height of the map in units.
        cell_size: Width/height of one grid cell in units.
        grid_dimension: Number of cells per row/column.
    """

    def __init__(self, map_size: int = MAP_SIZE, cell_size: int = CELL_SIZE) -> None:
        """Create a grid map.

        Args:
            map_size: Map width/height in units (default 800).
            cell_size: Cell width/height in units (default 100).

        Raises:
            ValueError: If the map size is not a multiple of the cell size.
        """
        if cell_size <= 0 or map_size % cell_size != 0:
            raise ValueError("map_size must be a positive multiple of cell_size")
        self.map_size = map_size
        self.cell_size = cell_size
        self.grid_dimension = map_size // cell_size

    @staticmethod
    def _is_int(value: object) -> bool:
        """Return True if the value is a real integer (bool excluded)."""
        return isinstance(value, int) and not isinstance(value, bool)

    def is_valid_value(self, value: object) -> bool:
        """Check whether a single coordinate lies in the map range.

        Args:
            value: Candidate coordinate.

        Returns:
            True if the value is an integer within ``[0, map_size]``.
        """
        return self._is_int(value) and 0 <= value <= self.map_size

    def validate_point(self, x: int, y: int) -> None:
        """Validate that a point lies within the map.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Raises:
            ValueError: If either coordinate is not an integer in range.
        """
        if not (self.is_valid_value(x) and self.is_valid_value(y)):
            raise ValueError(
                f"Coordinate out of range 0-{self.map_size}: ({x}, {y})"
            )

    def cell_index(self, value: int) -> int:
        """Return the grid index of a coordinate, clamped to the grid.

        Args:
            value: Coordinate along one axis.

        Returns:
            Index in ``[0, grid_dimension - 1]``.
        """
        index = value // self.cell_size
        return min(max(index, 0), self.grid_dimension - 1)

    def cell_center_value(self, value: int) -> int:
        """Return the centre coordinate of the cell containing ``value``.

        Implements ``center = (value // 100) * 100 + 50`` with boundary
        clamping so that the value 800 maps to the last cell centre.

        Args:
            value: Coordinate along one axis.

        Returns:
            Centre coordinate of the containing cell.
        """
        return self.cell_index(value) * self.cell_size + self.cell_size // 2

    def to_cell_center(self, x: int, y: int) -> Tuple[int, int]:
        """Convert an input point to the centre of its grid cell.

        Args:
            x: X coordinate in range 0-800.
            y: Y coordinate in range 0-800.

        Returns:
            Tuple ``(center_x, center_y)``.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        self.validate_point(x, y)
        return self.cell_center_value(x), self.cell_center_value(y)

    def cell_of(self, x: int, y: int) -> Tuple[int, int]:
        """Return the ``(column, row)`` grid index for a point.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            Tuple ``(column, row)`` where row 0 is the bottom row (y small).
        """
        return self.cell_index(x), self.cell_index(y)

    def is_street(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street grid line.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            True when x or y is aligned with a grid line.
        """
        return x % self.cell_size == 0 or y % self.cell_size == 0
