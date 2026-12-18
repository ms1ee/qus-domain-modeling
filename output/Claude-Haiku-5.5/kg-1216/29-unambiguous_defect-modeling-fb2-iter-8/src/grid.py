"""Grid model for the 800x800 simulation map.

The map is an 8x8 grid of 100x100 cells. Grid lines (coordinates that are
multiples of 100) are streets. Intersections of grid lines are the candidate
restaurant/customer locations and the points where riders may stop.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = MAP_SIZE // CELL_SIZE

Point = Tuple[int, int]


@dataclass
class Cell:
    """A single 100x100 grid cell.

    Attributes:
        grid_x: Column index of the cell (0-7).
        grid_y: Row index of the cell (0-7).
        center_x: X coordinate of the cell center.
        center_y: Y coordinate of the cell center.
        is_street: True because every cell boundary lies on a street.
        is_location: True when the cell center is a restaurant/customer
            location (cell centers are never locations, so this is False).
    """

    grid_x: int
    grid_y: int
    center_x: int
    center_y: int
    is_street: bool
    is_location: bool


def cell_index(x: int, y: int, cell_size: int = CELL_SIZE) -> Point:
    """Return the (column, row) cell index that contains point ``(x, y)``.

    Coordinates outside the map are clamped to the nearest edge cell.

    Args:
        x: X coordinate.
        y: Y coordinate.
        cell_size: Size of one cell in units.

    Returns:
        Tuple ``(grid_x, grid_y)`` with values in ``0..GRID_DIM-1``.
    """
    gx = min(max(x // cell_size, 0), GRID_DIM - 1)
    gy = min(max(y // cell_size, 0), GRID_DIM - 1)
    return gx, gy


def cell_center(x: int, y: int, cell_size: int = CELL_SIZE) -> Point:
    """Return the center of the cell containing ``(x, y)``.

    Implements ``center_x = (grid_x // 100) * 100 + 50``.

    Args:
        x: X coordinate.
        y: Y coordinate.
        cell_size: Size of one cell in units.

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    gx, gy = cell_index(x, y, cell_size)
    half = cell_size // 2
    return gx * cell_size + half, gy * cell_size + half


def snap_to_intersection(value: int, cell_size: int = CELL_SIZE,
                         limit: int = MAP_SIZE) -> int:
    """Snap a coordinate to the nearest grid line (multiple of ``cell_size``).

    Values are clamped to ``0..limit`` first so that the result is always a
    valid map coordinate.

    Args:
        value: Raw coordinate supplied by the user.
        cell_size: Grid spacing.
        limit: Maximum map coordinate.

    Returns:
        The snapped coordinate.
    """
    clamped = min(max(int(value), 0), limit)
    snapped = ((clamped + cell_size // 2) // cell_size) * cell_size
    return min(max(snapped, 0), limit)


class Grid:
    """The 8x8 cell grid covering the 800x800 map."""

    def __init__(self, width: int = MAP_SIZE, height: int = MAP_SIZE,
                 cell_size: int = CELL_SIZE) -> None:
        """Create the grid and all of its cells.

        Args:
            width: Map width in units.
            height: Map height in units.
            cell_size: Size of one square cell in units.

        Raises:
            ValueError: If any dimension is not positive.
        """
        if width <= 0 or height <= 0 or cell_size <= 0:
            raise ValueError("Grid dimensions must be positive.")
        self.width = width
        self.height = height
        self.cell_size = cell_size
        self.cols = width // cell_size
        self.rows = height // cell_size
        self.cells: Dict[Point, Cell] = {}
        for gx in range(self.cols):
            for gy in range(self.rows):
                cx, cy = cell_center(gx * cell_size, gy * cell_size, cell_size)
                self.cells[(gx, gy)] = Cell(gx, gy, cx, cy, True, False)

    def contains(self, x: int, y: int) -> bool:
        """Return True if ``(x, y)`` lies within the map bounds."""
        return 0 <= x <= self.width and 0 <= y <= self.height

    def cell_at(self, x: int, y: int) -> Cell:
        """Return the Cell object that contains ``(x, y)``."""
        return self.cells[cell_index(x, y, self.cell_size)]

    def is_street(self, x: int, y: int) -> bool:
        """Return True if ``(x, y)`` lies on a grid line (a street)."""
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_intersection(self, x: int, y: int) -> bool:
        """Return True if ``(x, y)`` is a grid intersection (a location)."""
        return x % self.cell_size == 0 and y % self.cell_size == 0
