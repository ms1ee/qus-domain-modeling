"""Grid map model for the 800x800 dispatch area.

The area is split into an 8x8 grid of 100x100 unit cells. A cell lies on a
street when its column index or its row index is even; cells whose column and
row indices are both odd are city blocks. Positions are converted to the
centre of the cell that contains them using
``center = (coord // 100) * 100 + 50``.
"""

from typing import List, Sequence, Tuple

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = MAP_SIZE // CELL_SIZE
CELL_HALF = CELL_SIZE // 2

Point = Tuple[int, int]


def validate_coordinate(value: object, name: str = "coordinate") -> int:
    """Validate a single integer coordinate in the range 0-800.

    Args:
        value: Value to validate.
        name: Human readable name used in error messages.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"{name} must be in range 0-{MAP_SIZE}, got {value}")
    return value


def validate_point(point: Sequence[object]) -> Point:
    """Validate an ``(x, y)`` pair of integer coordinates.

    Args:
        point: Sequence with exactly two coordinates.

    Returns:
        A tuple ``(x, y)`` of validated integers.

    Raises:
        ValueError: If the sequence is malformed or a coordinate is invalid.
    """
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError(f"point must contain exactly two coordinates, got {point!r}")
    return validate_coordinate(x, "x"), validate_coordinate(y, "y")


def grid_index(coord: int) -> int:
    """Return the grid index (0-7) containing a coordinate.

    Values equal to the map edge (800) are clamped into the last cell.

    Args:
        coord: Coordinate in units.

    Returns:
        Grid index along one axis.
    """
    index = int(coord) // CELL_SIZE
    return max(0, min(GRID_DIMENSION - 1, index))


def to_center(x: int, y: int) -> Point:
    """Convert a coordinate pair to the centre of its grid cell.

    Args:
        x: X coordinate in units.
        y: Y coordinate in units.

    Returns:
        ``(center_x, center_y)`` of the containing cell.
    """
    return (grid_index(x) * CELL_SIZE + CELL_HALF,
            grid_index(y) * CELL_SIZE + CELL_HALF)


class Cell:
    """A single 100x100 unit cell of the grid map.

    Attributes:
        grid_x: Column index (0-7).
        grid_y: Row index (0-7).
        center_x: X coordinate of the cell centre.
        center_y: Y coordinate of the cell centre.
        is_street: True if the cell lies on a street lane.
    """

    __slots__ = ("grid_x", "grid_y", "center_x", "center_y", "is_street")

    def __init__(self, grid_x: int, grid_y: int, is_street: bool) -> None:
        """Create a cell.

        Args:
            grid_x: Column index.
            grid_y: Row index.
            is_street: Whether the cell is a street cell.
        """
        self.grid_x = grid_x
        self.grid_y = grid_y
        self.center_x = grid_x * CELL_SIZE + CELL_HALF
        self.center_y = grid_y * CELL_SIZE + CELL_HALF
        self.is_street = is_street

    @property
    def center(self) -> Point:
        """Return the centre point of the cell."""
        return (self.center_x, self.center_y)

    @property
    def index(self) -> Point:
        """Return the grid index ``(grid_x, grid_y)`` of the cell."""
        return (self.grid_x, self.grid_y)

    def __repr__(self) -> str:
        return (f"Cell({self.grid_x}, {self.grid_y}, "
                f"center=({self.center_x}, {self.center_y}), "
                f"street={self.is_street})")


class GridMap:
    """The 8x8 grid representing the 800x800 coordinate system.

    Attributes:
        map_size: Edge length of the map in units (800).
        cell_size: Edge length of one cell in units (100).
        grid_dimension: Number of cells along each axis (8).
    """

    def __init__(self) -> None:
        """Build the grid and classify every cell as street or block."""
        self.map_size = MAP_SIZE
        self.cell_size = CELL_SIZE
        self.grid_dimension = GRID_DIMENSION
        self._cells: List[List[Cell]] = [
            [Cell(gx, gy, self._is_street(gx, gy))
             for gy in range(GRID_DIMENSION)]
            for gx in range(GRID_DIMENSION)
        ]

    @staticmethod
    def _is_street(grid_x: int, grid_y: int) -> bool:
        """Return True if the cell at ``(grid_x, grid_y)`` lies on a street."""
        return grid_x % 2 == 0 or grid_y % 2 == 0

    def cell(self, grid_x: int, grid_y: int) -> Cell:
        """Return the cell at the given grid indices.

        Raises:
            IndexError: If the indices are outside the grid.
        """
        if not (0 <= grid_x < self.grid_dimension and
                0 <= grid_y < self.grid_dimension):
            raise IndexError(f"grid index out of range: ({grid_x}, {grid_y})")
        return self._cells[grid_x][grid_y]

    def cell_at(self, x: int, y: int) -> Cell:
        """Return the cell containing the coordinate ``(x, y)``."""
        return self._cells[grid_index(x)][grid_index(y)]

    def neighbors(self, grid_x: int, grid_y: int) -> List[Cell]:
        """Return the 4-connected neighbouring cells of a cell."""
        result = []
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = grid_x + dx, grid_y + dy
            if 0 <= nx < self.grid_dimension and 0 <= ny < self.grid_dimension:
                result.append(self._cells[nx][ny])
        return result

    def all_cells(self) -> List[Cell]:
        """Return a flat list of all 64 cells."""
        return [c for column in self._cells for c in column]
