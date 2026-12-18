"""Grid geometry for the 800x800 delivery area.

The map is divided into an 8x8 set of 100x100 cells. The centre of each cell
(points whose coordinates are both congruent to 50 modulo 100) is a restaurant
or customer location. All other points on the 50-unit lattice are street
points. Riders only move along lattice edges, so they always travel along
streets and never cut through a block.
"""

from __future__ import annotations

from dataclasses import dataclass

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = 8
LATTICE_STEP = 50
LATTICE_DIM = MAP_SIZE // LATTICE_STEP + 1
CELL_HALF = CELL_SIZE // 2

Point = tuple[int, int]


def snap_to_cell_center(value: int) -> int:
    """Convert a raw coordinate in 0..800 to the centre of its grid cell.

    The formula used is ``center = (value // 100) * 100 + 50``. Values outside
    the map are clipped to the map boundary first, and the value 800 is mapped
    into the last cell.

    Args:
        value: Raw coordinate.

    Returns:
        Integer coordinate of the cell centre along that axis.
    """
    clipped = max(0, min(MAP_SIZE, int(value)))
    cell = min(clipped // CELL_SIZE, GRID_DIMENSION - 1)
    return cell * CELL_SIZE + CELL_HALF


def is_valid_point(x: int, y: int) -> bool:
    """Return True if (x, y) is a lattice point inside the map."""
    return (0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE
            and x % LATTICE_STEP == 0 and y % LATTICE_STEP == 0)


def is_location(x: int, y: int) -> bool:
    """Return True if (x, y) is a restaurant/customer cell centre."""
    return x % CELL_SIZE == CELL_HALF and y % CELL_SIZE == CELL_HALF


def is_street(x: int, y: int) -> bool:
    """Return True if (x, y) is a valid lattice point on a street."""
    return is_valid_point(x, y) and not is_location(x, y)


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def grid_cell_of(x: int, y: int) -> tuple[int, int]:
    """Return the (grid_x, grid_y) index of the cell containing (x, y)."""
    gx = min(max(x, 0) // CELL_SIZE, GRID_DIMENSION - 1)
    gy = min(max(y, 0) // CELL_SIZE, GRID_DIMENSION - 1)
    return gx, gy


@dataclass(frozen=True)
class Cell:
    """One 100x100 unit cell of the grid map.

    Attributes:
        grid_x: Column index (0-7).
        grid_y: Row index (0-7).
        is_road: Whether the cell itself is a road (always False; streets
            lie on the cell boundaries).
        is_location: Whether the cell centre is a restaurant/customer spot.
    """

    grid_x: int
    grid_y: int
    is_road: bool = False
    is_location: bool = True


class GridMap:
    """Description of the 8x8 grid and helpers to enumerate its points."""

    def __init__(self, map_size: int = MAP_SIZE,
                 cell_size: int = CELL_SIZE,
                 grid_dimension: int = GRID_DIMENSION) -> None:
        """Create the grid map.

        Args:
            map_size: Side length of the map in units.
            cell_size: Side length of one cell in units.
            grid_dimension: Number of cells per row and column.
        """
        self.map_size = map_size
        self.cell_size = cell_size
        self.grid_dimension = grid_dimension
        self.cells = [Cell(gx, gy)
                      for gy in range(grid_dimension)
                      for gx in range(grid_dimension)]

    def cell_at(self, gx: int, gy: int) -> Cell:
        """Return the cell at column ``gx`` and row ``gy``.

        Raises:
            ValueError: If the indices are outside the grid.
        """
        if not (0 <= gx < self.grid_dimension and 0 <= gy < self.grid_dimension):
            raise ValueError(f"Cell index ({gx}, {gy}) outside the grid.")
        return self.cells[gy * self.grid_dimension + gx]

    def center_of(self, gx: int, gy: int) -> Point:
        """Return the centre point of the cell (gx, gy)."""
        self.cell_at(gx, gy)
        return (gx * self.cell_size + self.cell_size // 2,
                gy * self.cell_size + self.cell_size // 2)

    def road_points(self) -> list[Point]:
        """Return every lattice point that lies on a street."""
        return [(x, y)
                for x in range(0, self.map_size + 1, LATTICE_STEP)
                for y in range(0, self.map_size + 1, LATTICE_STEP)
                if is_street(x, y)]

    def location_points(self) -> list[Point]:
        """Return every restaurant/customer cell centre."""
        return [self.center_of(gx, gy)
                for gy in range(self.grid_dimension)
                for gx in range(self.grid_dimension)]
