"""Grid geometry helpers for the 8x8 dispatch map.

The 800x800 coordinate plane is divided into an 8x8 lattice of 100x100 cells.
Riders and orders always live on cell centres. The streets are the lines that
connect neighbouring cell centres, so every movement follows a street.
"""

from __future__ import annotations

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = 8
CELL_HALF = CELL_SIZE // 2


def is_valid_coord(value: object) -> bool:
    """Check whether ``value`` is an integer coordinate in range 0-800.

    Args:
        value: Candidate coordinate value.

    Returns:
        True if the value is a non-boolean integer within the map bounds.
    """
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and 0 <= value <= MAP_SIZE
    )


def validate_coord(value: object, name: str = "coordinate") -> int:
    """Validate a coordinate and return it.

    Args:
        value: Candidate coordinate value.
        name: Human readable name used in the error message.

    Returns:
        The validated integer coordinate.

    Raises:
        ValueError: If the value is not an integer in range 0-800.
    """
    if not is_valid_coord(value):
        raise ValueError(
            f"{name} must be an integer in range 0-{MAP_SIZE}, got {value!r}"
        )
    return value  # type: ignore[return-value]


def axis_cell(value: int) -> int:
    """Return the grid index (0-7) that contains an axis value.

    Values at the far edge (800) are clamped into the last cell.

    Args:
        value: Axis coordinate.

    Returns:
        Grid index along that axis.
    """
    index = value // CELL_SIZE
    return min(max(index, 0), GRID_DIM - 1)


def axis_center(value: int) -> int:
    """Convert an axis coordinate to the centre of its grid cell.

    Implements ``center = (grid // 100) * 100 + 50`` with edge clamping.

    Args:
        value: Axis coordinate.

    Returns:
        Centre coordinate of the containing cell.
    """
    return axis_cell(value) * CELL_SIZE + CELL_HALF


def to_cell_center(x: int, y: int) -> tuple[int, int]:
    """Convert an input point to the centre of its grid cell.

    Args:
        x: Input x coordinate (0-800).
        y: Input y coordinate (0-800).

    Returns:
        ``(center_x, center_y)`` tuple.
    """
    return axis_center(x), axis_center(y)


def point_to_cell(x: int, y: int) -> tuple[int, int]:
    """Return the ``(column, row)`` grid cell that contains a point.

    Args:
        x: Point x coordinate.
        y: Point y coordinate.

    Returns:
        Tuple of grid indices ``(i, j)``.
    """
    return axis_cell(x), axis_cell(y)


def cell_to_center(i: int, j: int) -> tuple[int, int]:
    """Return the centre point of grid cell ``(i, j)``.

    Args:
        i: Column index (0-7).
        j: Row index (0-7).

    Returns:
        Centre point ``(x, y)``.
    """
    return i * CELL_SIZE + CELL_HALF, j * CELL_SIZE + CELL_HALF


def manhattan(a: tuple[int, int], b: tuple[int, int]) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.

    Returns:
        Sum of absolute axis differences.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def in_grid(i: int, j: int) -> bool:
    """Return True when the cell index lies inside the 8x8 grid.

    Args:
        i: Column index.
        j: Row index.

    Returns:
        Whether the cell exists.
    """
    return 0 <= i < GRID_DIM and 0 <= j < GRID_DIM
