"""Grid coordinate system for the 800x800 delivery map.

The map is divided into 8x8 cells of 100x100 units. Grid lines (streets)
lie at coordinates that are multiples of 100. Restaurant and customer
locations are snapped to the top-left corner of the cell that contains
the input point, which always lies on a street intersection.
"""

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = MAP_SIZE // CELL_SIZE


class GridMap:
    """Describes the map geometry and coordinate conversion rules."""

    def __init__(self, map_size=MAP_SIZE, cell_size=CELL_SIZE):
        """Create a grid map.

        Args:
            map_size: Width and height of the map in units.
            cell_size: Width and height of one grid cell in units.
        """
        self.map_size = map_size
        self.cell_size = cell_size
        self.grid_dimension = map_size // cell_size

    def clamp(self, value):
        """Clamp a coordinate to the valid map range ``[0, map_size]``.

        Args:
            value: Raw coordinate (any number).

        Returns:
            An integer coordinate within the map bounds.
        """
        return max(0, min(self.map_size, int(value)))

    def snap(self, value):
        """Convert one coordinate to the top-left corner of its grid cell.

        Args:
            value: Raw coordinate.

        Returns:
            The integer multiple of ``cell_size`` at or below the clamped value.
        """
        clamped = self.clamp(value)
        return (clamped // self.cell_size) * self.cell_size

    def snap_point(self, x, y):
        """Snap an (x, y) point to its grid cell's top-left corner.

        Args:
            x: Raw x coordinate.
            y: Raw y coordinate.

        Returns:
            Tuple ``(grid_x, grid_y)`` of snapped integer coordinates.
        """
        return self.snap(x), self.snap(y)

    def is_street(self, x, y):
        """Return True if the point lies on a street (grid line).

        Args:
            x: x coordinate.
            y: y coordinate.

        Returns:
            True when x or y is aligned with a grid line.
        """
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def contains(self, x, y):
        """Return True if the point lies inside the map bounds.

        Args:
            x: x coordinate.
            y: y coordinate.

        Returns:
            True when both coordinates are within ``[0, map_size]``.
        """
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def cell_of(self, x, y):
        """Return the (column, row) index of the cell containing a point.

        Args:
            x: x coordinate.
            y: y coordinate.

        Returns:
            Tuple ``(col, row)`` with indices in ``[0, grid_dimension - 1]``.
        """
        col = min(int(x) // self.cell_size, self.grid_dimension - 1)
        row = min(int(y) // self.cell_size, self.grid_dimension - 1)
        return max(0, col), max(0, row)
