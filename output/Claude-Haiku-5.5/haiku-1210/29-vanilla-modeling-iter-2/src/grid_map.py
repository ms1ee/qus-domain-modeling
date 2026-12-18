"""Grid map definitions for the 8x8 dispatch grid.

The map is an 800x800 coordinate system split into 8x8 cells of 100x100
units. Points whose coordinates are multiples of 100 lie on streets (grid
lines). Cell centers are located at ``grid_index * 100 + 50``.
"""

from dataclasses import dataclass
from typing import List, Tuple

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = 8
CELL_TYPES = ("restaurant", "customer", "road", "empty")


def clamp_coordinate(value: int) -> int:
    """Clamp a coordinate into the closed range [0, MAP_SIZE].

    Args:
        value: Raw coordinate value.

    Returns:
        Integer coordinate within the map bounds.
    """
    return max(0, min(MAP_SIZE, int(value)))


def cell_index(value: int) -> int:
    """Return the grid index (0-7) containing a coordinate.

    Coordinates at the far boundary (800) are mapped into the last cell.

    Args:
        value: Coordinate value in units.

    Returns:
        Grid index along one axis.
    """
    clamped = min(clamp_coordinate(value), MAP_SIZE - 1)
    return clamped // CELL_SIZE


def cell_center(value: int) -> int:
    """Convert a coordinate into the center of its grid cell along one axis.

    Implements ``center = (grid // 100) * 100 + 50``.

    Args:
        value: Coordinate value in units (0-800).

    Returns:
        Center coordinate of the containing cell.
    """
    return cell_index(value) * CELL_SIZE + CELL_SIZE // 2


def to_cell_center(x: int, y: int) -> Tuple[int, int]:
    """Transform an input point into the center point of its grid cell.

    Args:
        x: Input x coordinate.
        y: Input y coordinate.

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    return cell_center(x), cell_center(y)


def is_street_point(x: int, y: int) -> bool:
    """Return True when a point lies on a street (grid line).

    Args:
        x: x coordinate.
        y: y coordinate.

    Returns:
        True if x or y is a multiple of the cell size.
    """
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def is_valid_point(x: int, y: int) -> bool:
    """Check that a point lies within the map bounds.

    Args:
        x: x coordinate.
        y: y coordinate.

    Returns:
        True when both coordinates are within 0-800 inclusive.
    """
    return 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE


@dataclass
class GridCell:
    """A single 100x100 cell of the grid map.

    Attributes:
        grid_x: Column index (0-7).
        grid_y: Row index (0-7).
        center_x: x coordinate of the cell center.
        center_y: y coordinate of the cell center.
        is_street: Whether the cell is bounded by streets.
        cell_type: One of restaurant, customer, road, empty.
    """

    grid_x: int
    grid_y: int
    center_x: int
    center_y: int
    is_street: bool = True
    cell_type: str = "empty"


class GridMap:
    """8x8 grid representation of the 800x800 map."""

    def __init__(self) -> None:
        """Build the 64 cells of the map."""
        self.map_size = MAP_SIZE
        self.cell_size = CELL_SIZE
        self.grid_dimension = GRID_DIMENSION
        self.cells: List[List[GridCell]] = [
            [
                GridCell(gx, gy, gx * CELL_SIZE + CELL_SIZE // 2,
                         gy * CELL_SIZE + CELL_SIZE // 2)
                for gy in range(GRID_DIMENSION)
            ]
            for gx in range(GRID_DIMENSION)
        ]

    def get_cell(self, x: int, y: int) -> GridCell:
        """Return the cell containing the point ``(x, y)``.

        Args:
            x: x coordinate.
            y: y coordinate.

        Returns:
            The corresponding GridCell.
        """
        return self.cells[cell_index(x)][cell_index(y)]

    def mark(self, x: int, y: int, cell_type: str) -> None:
        """Set the type of the cell containing ``(x, y)``.

        Args:
            x: x coordinate.
            y: y coordinate.
            cell_type: One of CELL_TYPES.

        Raises:
            ValueError: If the cell type is unknown.
        """
        if cell_type not in CELL_TYPES:
            raise ValueError(f"Unknown cell type: {cell_type}")
        self.get_cell(x, y).cell_type = cell_type
