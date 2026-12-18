"""Coordinate helpers for the 800x800 map divided into an 8x8 grid.

Each grid cell is 100x100 units. Input coordinates are converted to the
centre of the cell that contains them using
``center = (coord // 100) * 100 + 50``. Streets run through the cell
centres, so every point on a street has ``x % 100 == 50`` or
``y % 100 == 50``.
"""

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = 8
CELL_HALF = CELL_SIZE // 2


def validate_coordinate(value, name="coordinate"):
    """Validate that ``value`` is an integer within the map range.

    Args:
        value: Candidate coordinate.
        name: Human readable name used in error messages.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an integer or lies outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"{name} must be within 0-{MAP_SIZE}, got {value}")
    return value


def grid_index(value):
    """Return the grid cell index (0-7) that contains a coordinate.

    Out-of-range values are clamped so that boundary coordinates such as
    800 map to the last cell instead of an invalid index.

    Args:
        value: Map coordinate in units.

    Returns:
        Integer cell index between 0 and ``GRID_DIMENSION - 1``.
    """
    clamped = min(max(int(value), 0), MAP_SIZE - 1)
    return min(clamped // CELL_SIZE, GRID_DIMENSION - 1)


def cell_center(value):
    """Return the centre coordinate of the cell containing ``value``.

    Args:
        value: Map coordinate in units.

    Returns:
        Integer centre coordinate, ``(grid // 100) * 100 + 50``.
    """
    return grid_index(value) * CELL_SIZE + CELL_HALF


def is_street_point(x, y):
    """Return True when a point lies on a street (cell-centre grid line).

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        True if either coordinate lies on a street line.
    """
    return x % CELL_SIZE == CELL_HALF or y % CELL_SIZE == CELL_HALF


class Location:
    """A map location stored as its cell centre plus grid indexes.

    Attributes:
        raw_x, raw_y: Original user-supplied coordinates.
        x, y: Centre of the containing grid cell (map units).
        grid_x, grid_y: Grid cell indexes (0-7).
    """

    __slots__ = ("raw_x", "raw_y", "x", "y", "grid_x", "grid_y")

    def __init__(self, raw_x, raw_y):
        """Create a location from raw coordinates.

        Args:
            raw_x: X coordinate in range 0-800.
            raw_y: Y coordinate in range 0-800.

        Raises:
            ValueError: If either coordinate is invalid.
        """
        self.raw_x = validate_coordinate(raw_x, "x")
        self.raw_y = validate_coordinate(raw_y, "y")
        self.grid_x = grid_index(self.raw_x)
        self.grid_y = grid_index(self.raw_y)
        self.x = cell_center(self.raw_x)
        self.y = cell_center(self.raw_y)

    def as_point(self):
        """Return the cell-centre coordinates as a tuple ``(x, y)``."""
        return (self.x, self.y)

    def cell(self):
        """Return the grid cell as a tuple ``(grid_x, grid_y)``."""
        return (self.grid_x, self.grid_y)

    def to_dict(self):
        """Return a JSON-serialisable dictionary of the location."""
        return {
            "raw_x": self.raw_x,
            "raw_y": self.raw_y,
            "x": self.x,
            "y": self.y,
            "grid_x": self.grid_x,
            "grid_y": self.grid_y,
        }

    def __repr__(self):
        return (f"Location(x={self.x}, y={self.y}, "
                f"grid=({self.grid_x}, {self.grid_y}))")
