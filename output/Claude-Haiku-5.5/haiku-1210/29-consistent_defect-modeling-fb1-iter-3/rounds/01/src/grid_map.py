"""Grid geometry helpers for the simulated 800x800 map.

The map is an 8x8 lattice of 100x100 cells.  Lines at multiples of 100 are
streets; a point is an intersection when both of its coordinates are
multiples of 100.
"""

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSIONS = MAP_SIZE // CELL_SIZE
INPUT_MIN = 0
INPUT_MAX = 1000


def clamp_coordinate(value):
    """Clamp an integer coordinate into the map range [0, MAP_SIZE].

    Args:
        value: Raw coordinate value.

    Returns:
        int: The clamped coordinate.
    """
    return max(0, min(int(value), MAP_SIZE))


def snap_to_corner(value):
    """Return the top-left corner (grid line) of the cell containing ``value``.

    Args:
        value: Raw coordinate value (0-800).

    Returns:
        int: Multiple of CELL_SIZE, e.g. 150 -> 100.
    """
    return (clamp_coordinate(value) // CELL_SIZE) * CELL_SIZE


def cell_center(value):
    """Return the centre coordinate of the cell containing ``value``.

    Uses ``center = (value // 100) * 100 + 50`` with the index clamped to the
    last cell so that the map edge does not produce an out-of-range centre.

    Args:
        value: Raw coordinate value.

    Returns:
        int: Centre coordinate of the cell.
    """
    index = min(clamp_coordinate(value) // CELL_SIZE, GRID_DIMENSIONS - 1)
    return index * CELL_SIZE + CELL_SIZE // 2


class GridMap:
    """Describes the street grid used for routing and display.

    Attributes:
        map_size (int): Side length of the map in units.
        cell_size (int): Side length of one grid cell in units.
        grid_dimensions (int): Number of cells per row/column.
    """

    def __init__(self, map_size=MAP_SIZE, cell_size=CELL_SIZE):
        """Create the grid description.

        Args:
            map_size: Side length of the map in units.
            cell_size: Side length of a single cell in units.
        """
        self.map_size = map_size
        self.cell_size = cell_size
        self.grid_dimensions = map_size // cell_size

    def is_valid_point(self, x, y):
        """Return True when (x, y) lies inside the map.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            bool: Whether the point is within 0..map_size on both axes.
        """
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_street(self, x, y):
        """Return True when the point lies on a street (grid line).

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            bool: True if x or y is a multiple of the cell size.
        """
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_intersection(self, x, y):
        """Return True when both coordinates are grid lines.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            bool: True for restaurant/customer style intersection points.
        """
        return x % self.cell_size == 0 and y % self.cell_size == 0

    def cell_of(self, x, y):
        """Return the (column, row) index of the cell containing the point.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            tuple[int, int]: Cell indices clamped to the grid.
        """
        last = self.grid_dimensions - 1
        col = min(max(x, 0) // self.cell_size, last)
        row = min(max(y, 0) // self.cell_size, last)
        return col, row
