"""Grid map definitions for the 800x800 unit, 8x8 cell delivery area.

Each cell is 100x100 units. Cell centres are located at ``100 * k + 50``.
Cells whose column or row index is even are treated as street cells; the
remaining cells are city blocks. Streets are the preferred route corridors
for riders.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8


def clamp(value: int, low: int, high: int) -> int:
    """Clamp ``value`` into the inclusive range ``[low, high]``."""
    return max(low, min(high, value))


def cell_of(x: int, y: int) -> Tuple[int, int]:
    """Return the grid cell index ``(grid_x, grid_y)`` containing a point.

    Coordinates outside the map are clamped onto the nearest border cell so
    that abnormal values never raise an exception.
    """
    gx = clamp(int(x) // CELL_SIZE, 0, GRID_SIZE - 1)
    gy = clamp(int(y) // CELL_SIZE, 0, GRID_SIZE - 1)
    return gx, gy


def cell_center(x: int, y: int) -> Tuple[int, int]:
    """Convert a coordinate to the centre point of its grid cell.

    Implements ``center_x = (grid_x // 100) * 100 + 50``.
    """
    gx, gy = cell_of(x, y)
    return gx * CELL_SIZE + CELL_SIZE // 2, gy * CELL_SIZE + CELL_SIZE // 2


def is_street_cell(gx: int, gy: int) -> bool:
    """Return ``True`` when the grid cell belongs to the street network."""
    return gx % 2 == 0 or gy % 2 == 0


def is_street_point(x: int, y: int) -> bool:
    """Return ``True`` when the point lies on a street cell."""
    return is_street_cell(*cell_of(x, y))


@dataclass
class GridCell:
    """A single 100x100 unit cell of the map.

    Attributes:
        grid_x: Column index (0-7).
        grid_y: Row index (0-7).
        cell_type: ``"street"`` or ``"block"``.
        is_street: ``True`` if the cell is part of the street network.
    """

    grid_x: int
    grid_y: int
    cell_type: str
    is_street: bool


class GridMap:
    """The 8x8 grid representing the 800x800 coordinate system."""

    def __init__(self, width: int = MAP_SIZE, height: int = MAP_SIZE,
                 cell_size: int = CELL_SIZE) -> None:
        """Create the grid and populate all 64 cells.

        Args:
            width: Map width in units.
            height: Map height in units.
            cell_size: Size of one cell in units.
        """
        self.width = width
        self.height = height
        self.cell_size = cell_size
        self.cells: Dict[Tuple[int, int], GridCell] = {}
        for gy in range(GRID_SIZE):
            for gx in range(GRID_SIZE):
                street = is_street_cell(gx, gy)
                self.cells[(gx, gy)] = GridCell(
                    grid_x=gx,
                    grid_y=gy,
                    cell_type="street" if street else "block",
                    is_street=street,
                )

    def get_cell(self, x: int, y: int) -> GridCell:
        """Return the cell containing the point ``(x, y)``."""
        return self.cells[cell_of(x, y)]

    @staticmethod
    def is_valid_point(x: int, y: int) -> bool:
        """Return ``True`` when ``(x, y)`` lies inside the 0-800 range."""
        return 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE
