"""Grid map definition for the 800x800 simulation area.

The map is divided into an 8x8 grid of 100x100 cells. Streets run along the
grid lines whose coordinates are multiples of the cell size.
"""

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = MAP_SIZE // CELL_SIZE


class GridMap:
    """Describes the grid geometry and provides coordinate conversions."""

    def __init__(self, map_size: int = MAP_SIZE, cell_size: int = CELL_SIZE) -> None:
        """Create a grid map.

        Args:
            map_size: Side length of the square map in units.
            cell_size: Side length of one grid cell in units.

        Raises:
            ValueError: If the sizes are not positive or do not divide evenly.
        """
        if map_size <= 0 or cell_size <= 0 or map_size % cell_size != 0:
            raise ValueError("map_size must be a positive multiple of cell_size")
        self.map_size = map_size
        self.cell_size = cell_size
        self.grid_dimension = map_size // cell_size

    def is_valid_coordinate(self, x: int, y: int) -> bool:
        """Return True if both coordinates are integers within the map range."""
        if isinstance(x, bool) or isinstance(y, bool):
            return False
        if not isinstance(x, int) or not isinstance(y, int):
            return False
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def clamp(self, value: int) -> int:
        """Clamp a coordinate into the range ``[0, map_size]``."""
        return max(0, min(self.map_size, int(value)))

    def to_cell(self, x: int, y: int):
        """Return the ``(col, row)`` grid cell containing the point.

        Coordinates on the far boundary (e.g. 800) belong to the last cell.
        """
        col = min(self.clamp(x) // self.cell_size, self.grid_dimension - 1)
        row = min(self.clamp(y) // self.cell_size, self.grid_dimension - 1)
        return col, row

    def cell_center(self, x: int, y: int):
        """Convert a coordinate to the center point of its grid cell.

        Uses ``center = (grid // cell_size) * cell_size + cell_size // 2``.
        """
        col, row = self.to_cell(x, y)
        half = self.cell_size // 2
        return col * self.cell_size + half, row * self.cell_size + half

    def is_street_x(self, x: int) -> bool:
        """Return True if a vertical street lies at column coordinate ``x``."""
        return x % self.cell_size == 0

    def is_street_y(self, y: int) -> bool:
        """Return True if a horizontal street lies at row coordinate ``y``."""
        return y % self.cell_size == 0

    def is_on_street(self, x: int, y: int) -> bool:
        """Return True if the point lies on any street."""
        return self.is_street_x(x) or self.is_street_y(y)
