"""Grid geometry for the 800x800 simulation map.

The map is divided into an 8x8 grid of 100x100 unit cells. Streets run along
the grid lines (x or y is a multiple of 100). The center of cell
(grid_x, grid_y) is at ``(grid_x * 100 + 50, grid_y * 100 + 50)``.
"""

from dataclasses import dataclass

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = 8
LATTICE_STEP = 50


def validate_coordinate(value, name="coordinate"):
    """Validate that ``value`` is an integer within the map range.

    Args:
        value: Value to validate.
        name: Human readable name used in error messages.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an integer or is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"{name} must be in range 0-{MAP_SIZE}, got {value}")
    return value


def cell_index(value):
    """Convert a map coordinate to a grid index.

    Coordinates on the far edge (800) are clamped into the last cell (7).

    Args:
        value: Map coordinate (0-800).

    Returns:
        Grid index in the range 0-7.
    """
    return min(max(int(value) // CELL_SIZE, 0), GRID_DIM - 1)


def cell_center(x, y):
    """Return the center point of the grid cell containing ``(x, y)``.

    Args:
        x: Map x coordinate.
        y: Map y coordinate.

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    half = CELL_SIZE // 2
    return (cell_index(x) * CELL_SIZE + half, cell_index(y) * CELL_SIZE + half)


def is_street_point(x, y):
    """Return True if the point lies on a street (a grid line).

    Args:
        x: Map x coordinate.
        y: Map y coordinate.
    """
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


@dataclass(frozen=True)
class Location:
    """A point on the map together with its grid cell.

    Attributes:
        x: Map x coordinate.
        y: Map y coordinate.
        grid_x: Grid column index.
        grid_y: Grid row index.
    """

    x: int
    y: int
    grid_x: int
    grid_y: int

    @classmethod
    def from_point(cls, x, y):
        """Build a Location from raw map coordinates."""
        return cls(x, y, cell_index(x), cell_index(y))


@dataclass
class Cell:
    """A single 100x100 grid cell.

    Attributes:
        grid_x: Grid column index.
        grid_y: Grid row index.
        center_x: X coordinate of the cell center.
        center_y: Y coordinate of the cell center.
        is_street: True if the cell center lies on a street.
    """

    grid_x: int
    grid_y: int
    center_x: int
    center_y: int
    is_street: bool = False


class Grid:
    """The 8x8 grid of cells covering the 800x800 map.

    Attributes:
        width: Number of columns.
        height: Number of rows.
        cell_size: Edge length of a cell in map units.
        cells: Flat list of Cell objects in row-major order.
    """

    def __init__(self, width=GRID_DIM, height=GRID_DIM, cell_size=CELL_SIZE):
        self.width = width
        self.height = height
        self.cell_size = cell_size
        half = cell_size // 2
        self.cells = []
        for gy in range(height):
            for gx in range(width):
                cx = gx * cell_size + half
                cy = gy * cell_size + half
                self.cells.append(Cell(gx, gy, cx, cy, is_street_point(cx, cy)))

    def cell_at(self, grid_x, grid_y):
        """Return the Cell at the given grid indices.

        Raises:
            IndexError: If the indices are outside the grid.
        """
        if not (0 <= grid_x < self.width and 0 <= grid_y < self.height):
            raise IndexError(f"cell ({grid_x}, {grid_y}) is outside the grid")
        return self.cells[grid_y * self.width + grid_x]
