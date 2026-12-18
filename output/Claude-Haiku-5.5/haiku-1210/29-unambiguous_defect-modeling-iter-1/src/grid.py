"""Grid model: an 800x800 map composed of an 8x8 array of 100x100 cells."""

import constants as C


class GridCell:
    """One 100x100 cell of the map.

    Attributes:
        grid_x: Column index of the cell (0-7).
        grid_y: Row index of the cell (0-7).
        is_road: True when the cell borders streets (always true for cells
            in this model because every cell boundary is a street).
        is_location: True when a restaurant or customer lies on the cell.
    """

    def __init__(self, grid_x, grid_y):
        self.grid_x = grid_x
        self.grid_y = grid_y
        self.is_road = True
        self.is_location = False


class Grid:
    """Coordinate system and cell container for the simulator map.

    Points whose x or y coordinate is a multiple of the cell size lie on a
    street. Points where both coordinates are multiples of the cell size are
    street intersections ("nodes") where restaurants and customers are placed.
    """

    def __init__(self, width=C.GRID_SIZE, height=C.GRID_SIZE,
                 cell_size=C.CELL_SIZE):
        """Create the grid.

        Args:
            width: Number of cell columns.
            height: Number of cell rows.
            cell_size: Edge length of one cell in map units.
        """
        self.width = width
        self.height = height
        self.cell_size = cell_size
        self.map_size = width * cell_size
        self.cells = [[GridCell(i, j) for j in range(height)]
                      for i in range(width)]
        self.locations = set()

    def in_bounds(self, x, y):
        """Return True if (x, y) lies inside the map (inclusive bounds)."""
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_node(self, x, y):
        """Return True if (x, y) is a street intersection inside the map."""
        return (self.in_bounds(x, y)
                and x % self.cell_size == 0 and y % self.cell_size == 0)

    def is_road(self, x, y):
        """Return True if (x, y) lies on a street inside the map."""
        return self.in_bounds(x, y) and (
            x % self.cell_size == 0 or y % self.cell_size == 0)

    def snap_to_node(self, x, y):
        """Snap an arbitrary coordinate pair to the nearest intersection.

        Args:
            x: Input x coordinate (any integer).
            y: Input y coordinate (any integer).

        Returns:
            Tuple ``(x, y)`` of intersection coordinates clamped to the map.
        """
        return self._snap(x), self._snap(y)

    def _snap(self, value):
        """Round one coordinate to the nearest multiple of the cell size."""
        half = self.cell_size // 2
        snapped = ((value + half) // self.cell_size) * self.cell_size
        return max(0, min(self.map_size, snapped))

    def cell_at(self, x, y):
        """Return the GridCell containing (x, y), clamping boundary points."""
        col = min(max(x // self.cell_size, 0), self.width - 1)
        row = min(max(y // self.cell_size, 0), self.height - 1)
        return self.cells[col][row]

    def cell_center(self, x, y):
        """Return the centre point of the cell containing (x, y)."""
        cell = self.cell_at(x, y)
        half = self.cell_size // 2
        return (cell.grid_x * self.cell_size + half,
                cell.grid_y * self.cell_size + half)

    def register_location(self, x, y):
        """Mark (x, y) as a restaurant or customer location."""
        self.locations.add((x, y))
        self.cell_at(x, y).is_location = True

    def has_location(self, x, y):
        """Return True if (x, y) was registered as a location."""
        return (x, y) in self.locations
