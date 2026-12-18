"""Grid coordinate system for the 800x800 dispatch map.

The map is divided into an 8x8 grid of 100x100 unit cells. Grid lines
(coordinates that are multiples of 100) form the streets; the centre of
each cell is ``grid_x * 100 + 50``.
"""

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = MAP_SIZE // CELL_SIZE  # 8 cells per axis (64 total)


def validate_coordinate(value):
    """Validate that ``value`` is an integer within the map range.

    Args:
        value: Candidate coordinate.

    Returns:
        The coordinate as an ``int``.

    Raises:
        TypeError: If ``value`` is not an integer.
        ValueError: If ``value`` lies outside ``0..MAP_SIZE``.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"Coordinate must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"Coordinate {value} is out of range 0-{MAP_SIZE}")
    return value


def cell_index(coord):
    """Return the grid index (0..7) of a map coordinate.

    Coordinates equal to ``MAP_SIZE`` are assigned to the last cell so that
    the upper boundary is handled gracefully. Out-of-range values are
    clamped.

    Args:
        coord: Map coordinate in units.

    Returns:
        Integer grid index along one axis.
    """
    return min(max(int(coord), 0) // CELL_SIZE, GRID_DIMENSION - 1)


def to_cell_center(coord):
    """Convert a map coordinate to the centre of its grid cell.

    Implements ``center = (coord // 100) * 100 + 50`` with boundary clamping.

    Args:
        coord: Map coordinate in units (0-800).

    Returns:
        Integer coordinate of the cell centre along that axis.
    """
    return cell_index(coord) * CELL_SIZE + CELL_SIZE // 2


def cell_of(x, y):
    """Return the ``(grid_x, grid_y)`` pair containing point ``(x, y)``."""
    return cell_index(x), cell_index(y)


def is_street_coord(coord):
    """Return True if a coordinate lies on a street (grid line)."""
    return int(coord) % CELL_SIZE == 0


def is_street_point(x, y):
    """Return True if the point lies on any street (grid line)."""
    return is_street_coord(x) or is_street_coord(y)


def manhattan(a, b):
    """Return the Manhattan distance between two ``(x, y)`` points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Cell:
    """A single 100x100 unit cell of the grid map."""

    def __init__(self, grid_x, grid_y):
        """Create a cell at grid position ``(grid_x, grid_y)``.

        Args:
            grid_x: Column index (0-7).
            grid_y: Row index (0-7).
        """
        self.grid_x = grid_x
        self.grid_y = grid_y
        self.center_x = grid_x * CELL_SIZE + CELL_SIZE // 2
        self.center_y = grid_y * CELL_SIZE + CELL_SIZE // 2
        # Blocks are enclosed by streets (grid lines); cells are blocks.
        self.is_street = False

    @property
    def center(self):
        """Return the cell centre as an ``(x, y)`` tuple."""
        return (self.center_x, self.center_y)


class GridMap:
    """The 8x8 grid map composed of 64 cells."""

    def __init__(self, map_size=MAP_SIZE, cell_size=CELL_SIZE):
        """Build the grid map.

        Args:
            map_size: Side length of the square map in units.
            cell_size: Side length of a grid cell in units.
        """
        self.map_size = map_size
        self.cell_size = cell_size
        self.grid_dimension = map_size // cell_size
        self.cells = [
            Cell(gx, gy)
            for gy in range(self.grid_dimension)
            for gx in range(self.grid_dimension)
        ]
        self._index = {(c.grid_x, c.grid_y): c for c in self.cells}

    def get_cell(self, grid_x, grid_y):
        """Return the cell at ``(grid_x, grid_y)`` or None if out of bounds."""
        return self._index.get((grid_x, grid_y))

    def cell_for_point(self, x, y):
        """Return the cell that contains the map point ``(x, y)``."""
        return self.get_cell(cell_index(x), cell_index(y))
