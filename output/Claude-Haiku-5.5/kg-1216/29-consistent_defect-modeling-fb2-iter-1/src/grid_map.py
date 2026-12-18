"""Grid map model: an 8x8 grid of 100x100 cells over an 800x800 space."""

import config


class Cell:
    """A single grid cell of the map.

    Attributes:
        grid_x: Column index of the cell (0-based).
        grid_y: Row index of the cell (0-based).
        is_street: True when the cell boundary lies on streets.
    """

    def __init__(self, grid_x, grid_y, is_street=True):
        self.grid_x = grid_x
        self.grid_y = grid_y
        self.is_street = is_street

    def __repr__(self):
        return f"Cell({self.grid_x}, {self.grid_y})"


def validate_coordinate(value, name="coordinate"):
    """Validate that ``value`` is an integer within the map range.

    Args:
        value: Value to validate.
        name: Human-readable name used in error messages.

    Returns:
        int: The validated value.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if not config.COORD_MIN <= value <= config.COORD_MAX:
        raise ValueError(
            f"{name} must be between {config.COORD_MIN} and "
            f"{config.COORD_MAX}, got {value}"
        )
    return value


def _cell_center(value):
    """Return the centre coordinate of the cell containing ``value``.

    Implements ``center = (grid // 100) * 100 + 50``; values on the far edge
    (800) are clamped into the last cell so the centre stays on the map.
    """
    size = config.CELL_SIZE
    index = min(value // size, config.GRID_CELLS - 1)
    return index * size + size // 2


def snap_to_cell_origin(x, y):
    """Convert a coordinate to the centre point of its grid cell.

    The name is kept for compatibility with existing callers.

    Args:
        x: Horizontal coordinate (0-800).
        y: Vertical coordinate (0-800).

    Returns:
        tuple[int, int]: Cell-centre ``(x, y)`` point.
    """
    x = validate_coordinate(x, "x")
    y = validate_coordinate(y, "y")
    return _cell_center(x), _cell_center(y)


class GridMap:
    """The 8x8 grid map composed of 64 cells.

    Attributes:
        width: Map width in units.
        height: Map height in units.
        cell_size: Size of one cell in units.
        cols: Number of columns.
        rows: Number of rows.
        cells: Flat list of Cell objects (row-major).
    """

    def __init__(self, width=None, height=None, cell_size=None):
        self.width = config.MAP_SIZE if width is None else width
        self.height = config.MAP_SIZE if height is None else height
        self.cell_size = config.CELL_SIZE if cell_size is None else cell_size
        self.cols = self.width // self.cell_size
        self.rows = self.height // self.cell_size
        self.cells = [
            Cell(gx, gy)
            for gy in range(self.rows)
            for gx in range(self.cols)
        ]

    def cell_at(self, grid_x, grid_y):
        """Return the cell at the given grid indices.

        Raises:
            IndexError: If the indices are outside the grid.
        """
        if not (0 <= grid_x < self.cols and 0 <= grid_y < self.rows):
            raise IndexError(f"cell ({grid_x}, {grid_y}) is outside the grid")
        return self.cells[grid_y * self.cols + grid_x]

    def grid_index(self, x, y):
        """Return the grid indices ``(gx, gy)`` containing point ``(x, y)``.

        Coordinates on the far edge (e.g. 800) are clamped into the last cell.
        """
        gx = min(max(x // self.cell_size, 0), self.cols - 1)
        gy = min(max(y // self.cell_size, 0), self.rows - 1)
        return gx, gy

    def contains(self, x, y):
        """Return True when the point lies within the map bounds."""
        return 0 <= x <= self.width and 0 <= y <= self.height
