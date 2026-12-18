"""Grid map primitives: coordinate validation, grid conversion and map cells.

The simulated city is an 800x800 unit area divided into an 8x8 grid of
100x100 unit cells. Every cell centre lies on a street, and streets are the
centre lines of the rows and columns of cells.
"""

from typing import List, Tuple

import globalvar


def validate_coordinate(value: object, name: str = "coordinate") -> int:
    """Validate that ``value`` is an integer within the map range.

    Args:
        value: Candidate coordinate.
        name: Label used in error messages.

    Returns:
        The validated integer coordinate.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value is outside the map range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer, got {value!r}")
    upper = globalvar.config_value("map_size")
    if value < 0 or value > upper:
        raise ValueError(f"{name} must be between 0 and {upper}, got {value}")
    return value


def grid_index(coord: int) -> int:
    """Return the grid cell index (0..grid_size-1) containing ``coord``.

    Out-of-range values are clamped to the nearest valid cell so that
    abnormal coordinates never crash the grid calculations.

    Args:
        coord: Coordinate in map units.

    Returns:
        Cell index along one axis.
    """
    cell = globalvar.config_value("cell_size")
    size = globalvar.config_value("grid_size")
    return min(max(int(coord) // cell, 0), size - 1)


def cell_center(coord: int) -> int:
    """Convert a coordinate to the centre of its grid cell.

    Implements ``center = (grid_x // 100) * 100 + 50`` with clamping.

    Args:
        coord: Coordinate in map units.

    Returns:
        Centre coordinate of the containing cell.
    """
    cell = globalvar.config_value("cell_size")
    return grid_index(coord) * cell + cell // 2


def is_street_point(x: int, y: int) -> bool:
    """Return True if the point lies on a street (row or column centre line).

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.

    Returns:
        True when x or y is aligned with a street centre line.
    """
    cell = globalvar.config_value("cell_size")
    half = cell // 2
    return (x - half) % cell == 0 or (y - half) % cell == 0


class Location:
    """A point on the map, snapped to its grid cell centre.

    Attributes:
        raw_x: Original horizontal input coordinate.
        raw_y: Original vertical input coordinate.
        x: Horizontal coordinate of the cell centre.
        y: Vertical coordinate of the cell centre.
        grid_x: Column index of the cell.
        grid_y: Row index of the cell.
    """

    def __init__(self, x: int, y: int) -> None:
        """Create a location from raw map coordinates.

        Args:
            x: Raw horizontal coordinate (0-800).
            y: Raw vertical coordinate (0-800).
        """
        self.raw_x = validate_coordinate(x, "x")
        self.raw_y = validate_coordinate(y, "y")
        self.grid_x = grid_index(self.raw_x)
        self.grid_y = grid_index(self.raw_y)
        self.x = cell_center(self.raw_x)
        self.y = cell_center(self.raw_y)

    def center(self) -> Tuple[int, int]:
        """Return the cell-centre coordinates as a tuple."""
        return (self.x, self.y)

    def __repr__(self) -> str:
        return f"Location(x={self.x}, y={self.y}, grid=({self.grid_x},{self.grid_y}))"


class GridCell:
    """A single cell of the map grid.

    Attributes:
        row: Row index.
        col: Column index.
        is_street: Whether the cell lies on the street network.
        symbol: Display symbol for the cell.
    """

    def __init__(self, row: int, col: int, is_street: bool = True,
                 symbol: str = ".") -> None:
        self.row = row
        self.col = col
        self.is_street = is_street
        self.symbol = symbol


class GridMap:
    """The 8x8 grid representing the 800x800 coordinate system.

    Attributes:
        width: Number of columns.
        height: Number of rows.
        cell_size: Edge length of one cell in map units.
        cells: List of all :class:`GridCell` objects (row-major order).
    """

    def __init__(self, size: int = None, cell_size: int = None) -> None:
        """Build the grid.

        Args:
            size: Grid dimension; defaults to the configured grid size.
            cell_size: Cell edge length; defaults to the configured value.
        """
        self.width = int(size or globalvar.config_value("grid_size"))
        self.height = self.width
        self.cell_size = int(cell_size or globalvar.config_value("cell_size"))
        self.cells: List[GridCell] = [
            GridCell(row, col)
            for row in range(self.height)
            for col in range(self.width)
        ]

    def cell(self, row: int, col: int) -> GridCell:
        """Return the cell at ``row``/``col``.

        Raises:
            IndexError: If the position is outside the grid.
        """
        if not (0 <= row < self.height and 0 <= col < self.width):
            raise IndexError(f"cell ({row},{col}) is outside the grid")
        return self.cells[row * self.width + col]

    def center_of(self, row: int, col: int) -> Tuple[int, int]:
        """Return the map coordinates of the centre of cell ``row``/``col``."""
        return (col * self.cell_size + self.cell_size // 2,
                row * self.cell_size + self.cell_size // 2)

    def is_on_street(self, x: int, y: int) -> bool:
        """Return True if the map point lies on a street."""
        return is_street_point(x, y)
