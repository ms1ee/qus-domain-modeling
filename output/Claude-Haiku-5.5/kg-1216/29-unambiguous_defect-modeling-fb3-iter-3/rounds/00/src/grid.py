"""Grid map definitions for the food delivery dispatch simulator.

The city is an 800x800 unit square divided into an 8x8 grid of 100x100 cells.
Streets run along the grid lines (a point is on a road when its x or y is a
multiple of 100). Restaurants and customers are located at street
intersections, i.e. points where both coordinates are multiples of 100.
"""

from dataclasses import dataclass
from typing import List, Tuple

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = 8
NODE_STEP = CELL_SIZE

Point = Tuple[int, int]


@dataclass
class Cell:
    """A single 100x100 cell of the map.

    Attributes:
        grid_x: Column index of the cell (0-7).
        grid_y: Row index of the cell (0-7).
        center_x: X coordinate of the cell centre.
        center_y: Y coordinate of the cell centre.
        is_road: True if the cell is bounded by streets.
        is_restaurant_or_customer: True if a restaurant/customer sits on a corner.
    """

    grid_x: int
    grid_y: int
    center_x: int
    center_y: int
    is_road: bool = True
    is_restaurant_or_customer: bool = False


class GridMap:
    """The 8x8 cell map and its coordinate helpers.

    Attributes:
        map_size: Side length of the map in units (800).
        cell_size: Side length of a cell in units (100).
        width: Number of cell columns.
        height: Number of cell rows.
        cells: Flat list of all cells, row-major.
    """

    def __init__(self, map_size: int = MAP_SIZE, cell_size: int = CELL_SIZE) -> None:
        """Create the grid and its 64 cells.

        Args:
            map_size: Side length of the square map.
            cell_size: Side length of one grid cell.
        """
        self.map_size = map_size
        self.cell_size = cell_size
        self.width = map_size // cell_size
        self.height = map_size // cell_size
        self.cells: List[Cell] = []
        for gy in range(self.height):
            for gx in range(self.width):
                self.cells.append(
                    Cell(
                        grid_x=gx,
                        grid_y=gy,
                        center_x=gx * cell_size + cell_size // 2,
                        center_y=gy * cell_size + cell_size // 2,
                    )
                )

    def contains(self, x: int, y: int) -> bool:
        """Return True if the point lies inside the map bounds (inclusive)."""
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def _snap(self, value: int) -> int:
        """Round a single coordinate to the nearest street line and clamp it."""
        snapped = ((int(value) + NODE_STEP // 2) // NODE_STEP) * NODE_STEP
        return max(0, min(self.map_size, snapped))

    def snap_to_intersection(self, x: int, y: int) -> Point:
        """Adjust an arbitrary point to the nearest street intersection.

        Args:
            x: Raw x coordinate.
            y: Raw y coordinate.

        Returns:
            The nearest intersection point, clamped to the map bounds.
        """
        return (self._snap(x), self._snap(y))

    def is_intersection(self, x: int, y: int) -> bool:
        """Return True if (x, y) is a street intersection (restaurant/customer site)."""
        return self.contains(x, y) and x % NODE_STEP == 0 and y % NODE_STEP == 0

    def is_road(self, x: int, y: int) -> bool:
        """Return True if (x, y) lies on a street (grid line)."""
        return self.contains(x, y) and (x % NODE_STEP == 0 or y % NODE_STEP == 0)

    def cell_index(self, x: int, y: int) -> Tuple[int, int]:
        """Return the (grid_x, grid_y) cell index containing the point.

        Coordinates on the far edge are assigned to the last cell.
        """
        gx = min(max(int(x), 0) // self.cell_size, self.width - 1)
        gy = min(max(int(y), 0) // self.cell_size, self.height - 1)
        return gx, gy

    def cell_center(self, x: int, y: int) -> Point:
        """Return the centre point of the cell containing (x, y).

        Uses ``center = (grid // 100) * 100 + 50`` per axis.
        """
        gx, gy = self.cell_index(x, y)
        cell = self.get_cell(gx, gy)
        return cell.center_x, cell.center_y

    def get_cell(self, grid_x: int, grid_y: int) -> Cell:
        """Return the cell at the given column and row index."""
        return self.cells[grid_y * self.width + grid_x]

    def neighbors(self, x: int, y: int) -> List[Point]:
        """Return the adjacent intersections (4-connected) inside the map."""
        result: List[Point] = []
        for dx, dy in ((NODE_STEP, 0), (-NODE_STEP, 0), (0, NODE_STEP), (0, -NODE_STEP)):
            nx, ny = x + dx, y + dy
            if self.is_intersection(nx, ny):
                result.append((nx, ny))
        return result

    def all_intersections(self) -> List[Point]:
        """Return every street intersection on the map (9x9 lattice)."""
        return [
            (x, y)
            for y in range(0, self.map_size + 1, NODE_STEP)
            for x in range(0, self.map_size + 1, NODE_STEP)
        ]

    def register_location(self, point: Point) -> None:
        """Mark the cells touching a restaurant/customer location.

        Args:
            point: An intersection point used as a restaurant or customer site.
        """
        x, y = point
        base_gx = x // self.cell_size
        base_gy = y // self.cell_size
        for gx in (base_gx - 1, base_gx):
            for gy in (base_gy - 1, base_gy):
                if 0 <= gx < self.width and 0 <= gy < self.height:
                    self.get_cell(gx, gy).is_restaurant_or_customer = True
