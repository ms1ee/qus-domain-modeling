"""Grid map geometry for the 800x800 unit, 8x8 cell city."""

import config


class GridMap:
    """Describes the map dimensions and coordinate conversion rules.

    Attributes:
        map_size (int): Width and height of the map in units.
        cell_size (int): Edge length of one grid cell in units.
        grid_dimension (int): Number of cells per row and column.
    """

    def __init__(self, map_size=None, cell_size=None):
        """Create a grid map.

        Args:
            map_size (int, optional): Map edge length. Defaults to config.MAP_SIZE.
            cell_size (int, optional): Cell edge length. Defaults to config.CELL_SIZE.
        """
        self.map_size = map_size if map_size is not None else config.MAP_SIZE
        self.cell_size = cell_size if cell_size is not None else config.CELL_SIZE
        self.grid_dimension = self.map_size // self.cell_size

    def is_valid_coordinate(self, x, y):
        """Check whether a point lies inside the map bounds.

        Args:
            x (int): X coordinate.
            y (int): Y coordinate.

        Returns:
            bool: True if both coordinates are integers in [0, map_size].
        """
        return (
            isinstance(x, int)
            and isinstance(y, int)
            and 0 <= x <= self.map_size
            and 0 <= y <= self.map_size
        )

    def cell_index(self, x, y):
        """Return the (column, row) grid cell containing a point.

        Coordinates on the far edge are clamped into the last cell.

        Args:
            x (int): X coordinate.
            y (int): Y coordinate.

        Returns:
            tuple[int, int]: (column, row) indices.
        """
        limit = self.map_size - 1
        col = min(max(int(x), 0), limit) // self.cell_size
        row = min(max(int(y), 0), limit) // self.cell_size
        return col, row

    def to_cell_center(self, x, y):
        """Convert a point to the center of its grid cell.

        Implements ``center = (grid // 100) * 100 + 50`` for each axis.

        Args:
            x (int): X coordinate.
            y (int): Y coordinate.

        Returns:
            tuple[int, int]: Center point of the containing cell.
        """
        col, row = self.cell_index(x, y)
        half = self.cell_size // 2
        return col * self.cell_size + half, row * self.cell_size + half

    def is_street_line(self, value):
        """Return True if a coordinate lies on a street (grid line).

        Args:
            value (int): One coordinate value.

        Returns:
            bool: True when the value is a multiple of the cell size.
        """
        return value % self.cell_size == 0
