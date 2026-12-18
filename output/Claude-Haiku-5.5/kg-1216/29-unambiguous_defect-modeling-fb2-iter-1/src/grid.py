"""Grid geometry for the 800x800 map divided into 8x8 cells of 100 units.

Streets (roads) lie on lines where x or y is a multiple of 100. Cell centers
(x and y both ending in 50) are restaurant and customer locations. A rider
always stays on a street, except for the single step into or out of a cell.
"""

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = MAP_SIZE // CELL_SIZE
CELL_HALF = CELL_SIZE // 2
POINT_STEP = 50  # Resolution used by the ASCII map renderer.
SPAWN_OFFSET = 25  # Riders start off the integer-hundred lattice (not a location).


def is_valid_coordinate(value):
    """Return True when ``value`` is an integer within the map bounds.

    Args:
        value: Candidate coordinate.

    Returns:
        ``True`` for integers in ``[0, MAP_SIZE]``, otherwise ``False``.
    """
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= MAP_SIZE


def clamp_coordinate(value):
    """Clamp a numeric coordinate into the map range and round to an integer.

    Args:
        value: Numeric coordinate, possibly out of range.

    Returns:
        Integer coordinate in ``[0, MAP_SIZE]``.
    """
    return max(0, min(MAP_SIZE, int(round(value))))


def to_cell_center(x, y):
    """Snap a coordinate pair to the center of its grid cell.

    Uses ``center = (coord // 100) * 100 + 50``. Coordinates outside the map
    are clamped first, and the value 800 maps to the last cell.

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.

    Returns:
        Tuple ``(center_x, center_y)`` of integers.
    """
    x = clamp_coordinate(x)
    y = clamp_coordinate(y)
    col = min(x // CELL_SIZE, GRID_DIM - 1)
    row = min(y // CELL_SIZE, GRID_DIM - 1)
    return col * CELL_SIZE + CELL_HALF, row * CELL_SIZE + CELL_HALF


def is_on_street(x, y):
    """Return True when the point lies on a street grid line.

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.

    Returns:
        ``True`` if ``x`` or ``y`` is a multiple of the cell size.
    """
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def manhattan(point_a, point_b):
    """Return the Manhattan distance between two points.

    Args:
        point_a: Tuple ``(x, y)``.
        point_b: Tuple ``(x, y)``.

    Returns:
        Sum of absolute coordinate differences.
    """
    return abs(point_a[0] - point_b[0]) + abs(point_a[1] - point_b[1])


def nearest_street_column(center_x, reference_x):
    """Return the street column adjacent to a cell center that is closest to a reference.

    Args:
        center_x: X coordinate of a cell center.
        reference_x: X coordinate of the rider's current position.

    Returns:
        Street x coordinate (a multiple of the cell size) nearest to the reference.
    """
    left = (center_x // CELL_SIZE) * CELL_SIZE
    right = min(left + CELL_SIZE, MAP_SIZE)
    return min((left, right), key=lambda column: (abs(column - reference_x), column))


def spawn_point(index):
    """Return a deterministic road starting point for a rider.

    Riders start at points whose coordinates are both off the integer-hundred
    lattice (for example (25, 25) for rider 1), so they are road points rather
    than restaurant/customer locations. Subsequent riders fill the map in
    row-major order, wrapping around.

    Args:
        index: Rider identifier (1-based). Values below 1 are treated as 1.

    Returns:
        Tuple ``(x, y)`` of integers.
    """
    slot = (max(1, abs(int(index))) - 1) % (GRID_DIM * GRID_DIM)
    x = SPAWN_OFFSET + (slot % GRID_DIM) * CELL_SIZE
    y = SPAWN_OFFSET + (slot // GRID_DIM) * CELL_SIZE
    return x, y


class GridMap:
    """Describes the simulated 800x800 map made of square cells.

    Attributes:
        width: Map width in units.
        height: Map height in units.
        cell_size: Size of one grid cell in units.
        grid_dim: Number of cells per row/column.
    """

    def __init__(self, width=MAP_SIZE, height=MAP_SIZE, cell_size=CELL_SIZE):
        """Create a grid map.

        Args:
            width: Map width in units.
            height: Map height in units.
            cell_size: Size of one cell in units.
        """
        self.width = width
        self.height = height
        self.cell_size = cell_size
        self.grid_dim = width // cell_size

    def contains(self, x, y):
        """Return True if the point lies inside the map bounds."""
        return 0 <= x <= self.width and 0 <= y <= self.height

    def cell_index(self, x, y):
        """Return the ``(column, row)`` cell index containing the point."""
        col = min(max(x // self.cell_size, 0), self.grid_dim - 1)
        row = min(max(y // self.cell_size, 0), self.grid_dim - 1)
        return col, row

    def cell_center(self, x, y):
        """Return the center point of the cell containing the point."""
        return to_cell_center(x, y)

    def is_road(self, x, y):
        """Return True if the point lies on a street."""
        return is_on_street(x, y)

    def spawn_point(self, index):
        """Return a deterministic road point for a rider with the given id."""
        return spawn_point(index)
