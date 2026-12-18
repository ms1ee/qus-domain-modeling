"""Grid map definitions and coordinate conversion helpers.

The city is an 800x800 coordinate system divided into an 8x8 grid of
100x100 cells. Street lines lie on multiples of 100. Customer and restaurant
locations are converted to the centre of their cell.
"""

from typing import Tuple

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = MAP_SIZE // CELL_SIZE  # 8 x 8 cells


def validate_coordinate(value: object) -> int:
    """Validate a single coordinate.

    Args:
        value: Candidate coordinate value.

    Returns:
        The validated integer coordinate.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value lies outside the range 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"coordinate {value} is outside the range 0-{MAP_SIZE}")
    return value


def validate_point(point: object) -> Tuple[int, int]:
    """Validate an ``(x, y)`` point.

    Args:
        point: Any two-element iterable of coordinates.

    Returns:
        A tuple ``(x, y)`` of validated integers.

    Raises:
        ValueError: If the point does not contain exactly two valid coordinates.
    """
    try:
        x, y = point  # type: ignore[misc]
    except (TypeError, ValueError) as exc:
        raise ValueError("a point must contain exactly two coordinates") from exc
    return validate_coordinate(x), validate_coordinate(y)


def to_cell_center(value: int) -> int:
    """Convert a raw coordinate to the centre of its grid cell.

    The formula is ``center = (value // 100) * 100 + 50``. The upper map
    edge (800) is folded into the last cell.

    Args:
        value: Raw coordinate in the range 0-800.

    Returns:
        The coordinate of the cell centre along that axis.
    """
    validate_coordinate(value)
    index = min(value // CELL_SIZE, GRID_DIMENSION - 1)
    return index * CELL_SIZE + CELL_SIZE // 2


def to_grid_point(x: int, y: int) -> Tuple[int, int]:
    """Convert a raw ``(x, y)`` pair to its grid cell centre.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        The cell-centre point ``(cx, cy)``.
    """
    return to_cell_center(x), to_cell_center(y)


def is_street_line(value: int) -> bool:
    """Return True when a coordinate lies on a street grid line.

    Args:
        value: Coordinate along one axis.

    Returns:
        True when the coordinate is a multiple of the cell size.
    """
    return value % CELL_SIZE == 0


def is_on_street(x: int, y: int) -> bool:
    """Return True when a point lies on any street.

    Args:
        x: x coordinate.
        y: y coordinate.

    Returns:
        True when x or y is on a grid line.
    """
    return is_street_line(x) or is_street_line(y)


class GridMap:
    """Description of the simulated city grid.

    Attributes:
        map_size: Side length of the square map in units.
        cell_size: Side length of one grid cell in units.
        grid_dimension: Number of cells along each axis.
    """

    def __init__(
        self,
        map_size: int = MAP_SIZE,
        cell_size: int = CELL_SIZE,
        grid_dimension: int = GRID_DIMENSION,
    ) -> None:
        self.map_size = map_size
        self.cell_size = cell_size
        self.grid_dimension = grid_dimension

    def in_bounds(self, x: int, y: int) -> bool:
        """Return True when ``(x, y)`` lies inside the map.

        Args:
            x: x coordinate.
            y: y coordinate.

        Returns:
            True when both coordinates are within 0..map_size.
        """
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def cell_index(self, x: int, y: int) -> Tuple[int, int]:
        """Return the ``(column, row)`` cell index containing a point.

        Args:
            x: x coordinate.
            y: y coordinate.

        Returns:
            Zero-based column and row indices.
        """
        col = min(x // self.cell_size, self.grid_dimension - 1)
        row = min(y // self.cell_size, self.grid_dimension - 1)
        return col, row
