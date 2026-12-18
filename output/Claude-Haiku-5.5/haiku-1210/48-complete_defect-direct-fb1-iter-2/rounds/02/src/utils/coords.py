"""Coordinate utilities shared across the project.

All coordinates use the [row, column] convention.
"""

from typing import Any, Iterator, List, Sequence, Tuple

import numpy as np

Point = Tuple[int, int]

CARDINAL_STEPS: Tuple[Point, ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


def to_point(value: Any, name: str = "point") -> Point:
    """Convert a [row, column] list/tuple/ndarray into an integer tuple.

    Raises:
        TypeError: if the value is not a sequence or its items are not integers.
        ValueError: if the value does not contain exactly two coordinates.
    """
    if isinstance(value, np.ndarray):
        if value.ndim != 1:
            raise ValueError(f"{name} must be one-dimensional, got {value.ndim} dimensions")
        value = value.tolist()
    if not isinstance(value, (list, tuple)):
        raise TypeError(
            f"{name} must be a list, tuple or numpy array of two integers, "
            f"got {type(value).__name__}"
        )
    if len(value) != 2:
        raise ValueError(f"{name} must contain exactly two values [row, column], got {len(value)}")
    result = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {type(item).__name__}")
        result.append(int(item))
    return result[0], result[1]


def in_bounds(point: Point, shape: Sequence[int]) -> bool:
    """Return True if the point lies inside a 2D shape."""
    return 0 <= point[0] < shape[0] and 0 <= point[1] < shape[1]


def neighbors(point: Point, shape: Sequence[int], steps: Sequence[Point] = CARDINAL_STEPS) -> Iterator[Point]:
    """Yield in-bounds neighbours of a point using the given step offsets."""
    row, col = point
    for d_row, d_col in steps:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < shape[0] and 0 <= n_col < shape[1]:
            yield (n_row, n_col)


def point_to_list(point: Point) -> List[int]:
    """Convert a point tuple to a [row, column] list of Python ints."""
    return [int(point[0]), int(point[1])]


def path_to_list(path: Sequence[Point]) -> List[List[int]]:
    """Convert a sequence of points to a list of [row, column] lists."""
    return [point_to_list(p) for p in path]
