"""Grid geometry: the 800x800 map divided into an 8x8 lattice of 100x100 cells.

Streets are the cells whose row index or column index is even. Movement is
performed between adjacent cell centers, so every step follows a grid line.
"""

from typing import Dict, List, Tuple

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = MAP_SIZE // CELL_SIZE

Point = Tuple[int, int]


def validate_point(x: int, y: int) -> None:
    """Validate that both coordinates are integers within 0-800.

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.

    Raises:
        ValueError: If a coordinate is not an integer or is out of range.
    """
    for name, value in (("x", x), ("y", y)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"coordinate {name} must be an integer, got {value!r}")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(f"coordinate {name}={value} is outside the range 0-{MAP_SIZE}")


def cell_index(x: int, y: int) -> Point:
    """Return the grid cell index ``(grid_x, grid_y)`` containing a coordinate.

    Coordinates equal to 800 belong to the last cell (index 7).

    Args:
        x: Horizontal coordinate (0-800).
        y: Vertical coordinate (0-800).

    Returns:
        Tuple of cell indices, each in 0-7.
    """
    validate_point(x, y)
    gx = min(x // CELL_SIZE, GRID_DIMENSION - 1)
    gy = min(y // CELL_SIZE, GRID_DIMENSION - 1)
    return gx, gy


def to_grid_center(x: int, y: int) -> Point:
    """Snap a coordinate to the center point of its grid cell.

    Uses ``center = (grid // 100) * 100 + 50`` per axis, with boundary
    coordinates clamped to the last cell.

    Args:
        x: Horizontal coordinate (0-800).
        y: Vertical coordinate (0-800).

    Returns:
        The ``(center_x, center_y)`` tuple.
    """
    gx, gy = cell_index(x, y)
    return gx * CELL_SIZE + CELL_SIZE // 2, gy * CELL_SIZE + CELL_SIZE // 2


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.

    Returns:
        ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class GridCell:
    """A single 100x100 cell of the map."""

    def __init__(self, grid_x: int, grid_y: int) -> None:
        """Create a cell at the given lattice index.

        Args:
            grid_x: Column index (0-7).
            grid_y: Row index (0-7), increasing upward.
        """
        self.grid_x = grid_x
        self.grid_y = grid_y
        self.center_x = grid_x * CELL_SIZE + CELL_SIZE // 2
        self.center_y = grid_y * CELL_SIZE + CELL_SIZE // 2
        self.is_street = grid_x % 2 == 0 or grid_y % 2 == 0


class Grid:
    """The 8x8 lattice of ``GridCell`` objects covering the 800x800 map."""

    def __init__(self) -> None:
        """Build all 64 cells of the map."""
        self.map_size = MAP_SIZE
        self.cell_size = CELL_SIZE
        self.grid_dimension = GRID_DIMENSION
        self.cells: Dict[Point, GridCell] = {
            (gx, gy): GridCell(gx, gy)
            for gx in range(GRID_DIMENSION)
            for gy in range(GRID_DIMENSION)
        }

    def get_cell(self, grid_x: int, grid_y: int) -> GridCell:
        """Return the cell at the given index.

        Args:
            grid_x: Column index.
            grid_y: Row index.

        Returns:
            The matching ``GridCell``.
        """
        return self.cells[(grid_x, grid_y)]

    def in_bounds(self, grid_x: int, grid_y: int) -> bool:
        """Return True when the cell index lies inside the map.

        Args:
            grid_x: Column index.
            grid_y: Row index.
        """
        return 0 <= grid_x < GRID_DIMENSION and 0 <= grid_y < GRID_DIMENSION

    def is_street_cell(self, grid_x: int, grid_y: int) -> bool:
        """Return True when the cell lies on a street.

        Args:
            grid_x: Column index.
            grid_y: Row index.
        """
        return self.cells[(grid_x, grid_y)].is_street

    def neighbors(self, grid_x: int, grid_y: int) -> List[Point]:
        """Return the in-bounds 4-neighbours of a cell.

        Args:
            grid_x: Column index.
            grid_y: Row index.
        """
        candidates = (
            (grid_x + 1, grid_y),
            (grid_x - 1, grid_y),
            (grid_x, grid_y + 1),
            (grid_x, grid_y - 1),
        )
        return [(x, y) for x, y in candidates if self.in_bounds(x, y)]
