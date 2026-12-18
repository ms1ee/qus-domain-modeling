"""Grid map model for the simulated 800x800 city.

The city is divided into 8x8 cells of 100x100 units. Lines whose x or y
coordinate is a multiple of 100 are streets. Points where both coordinates
are multiples of 100 are locations (restaurants, customers, intersections).
"""

from config import DEFAULT_CONFIG

MAP_SIZE = DEFAULT_CONFIG["map_size"]
CELL_SIZE = DEFAULT_CONFIG["cell_size"]
GRID_CELLS = DEFAULT_CONFIG["grid_cells"]


class GridCell:
    """A single 100x100 cell of the map.

    Attributes:
        grid_x: Column index of the cell (0-7).
        grid_y: Row index of the cell (0-7).
        is_street: True, because every cell is bounded by streets.
        is_location: True, because every cell has a corner at a hundred.
    """

    def __init__(self, grid_x, grid_y):
        """Create a grid cell.

        Args:
            grid_x: Column index of the cell.
            grid_y: Row index of the cell.
        """
        self.grid_x = grid_x
        self.grid_y = grid_y
        self.is_street = True
        self.is_location = True

    @property
    def origin(self):
        """Return the top-left corner of the cell in map units."""
        return (self.grid_x * CELL_SIZE, self.grid_y * CELL_SIZE)


class GridMap:
    """The 8x8 grid of cells and coordinate helper functions.

    Attributes:
        width: Map width in units.
        height: Map height in units.
        cell_size: Size of one cell in units.
        cells: Dictionary mapping (grid_x, grid_y) to GridCell.
    """

    def __init__(self, width=MAP_SIZE, height=MAP_SIZE, cell_size=CELL_SIZE):
        """Build the grid map.

        Args:
            width: Map width in units.
            height: Map height in units.
            cell_size: Size of one cell in units.
        """
        self.width = width
        self.height = height
        self.cell_size = cell_size
        self.cells = {}
        for gx in range(width // cell_size):
            for gy in range(height // cell_size):
                self.cells[(gx, gy)] = GridCell(gx, gy)

    @staticmethod
    def snap_value(value):
        """Snap one coordinate to the top-left corner of its grid cell.

        Values outside 0-800 are clamped first. The far boundary (800) lies
        outside the 8 cells, so it is snapped into the last cell (700).

        Args:
            value: Integer coordinate.

        Returns:
            int: Snapped coordinate, a multiple of CELL_SIZE in 0-700.
        """
        clamped = max(0, min(int(value), MAP_SIZE))
        cell = min(clamped // CELL_SIZE, GRID_CELLS - 1)
        return cell * CELL_SIZE

    @classmethod
    def snap_point(cls, x, y):
        """Snap an (x, y) point to the top-left corner of its grid cell.

        Args:
            x: Input x coordinate.
            y: Input y coordinate.

        Returns:
            tuple[int, int]: Snapped (x, y).
        """
        return cls.snap_value(x), cls.snap_value(y)

    @staticmethod
    def is_street(x, y):
        """Return True if the point lies on a street (grid line)."""
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def is_location(x, y):
        """Return True if the point is a restaurant/customer location."""
        return x % CELL_SIZE == 0 and y % CELL_SIZE == 0

    @staticmethod
    def cell_of(x, y):
        """Return the (grid_x, grid_y) cell index containing a point."""
        return (min(int(x) // CELL_SIZE, GRID_CELLS - 1),
                min(int(y) // CELL_SIZE, GRID_CELLS - 1))

    def get_cell(self, x, y):
        """Return the GridCell containing a point."""
        return self.cells[self.cell_of(x, y)]

    def in_bounds(self, x, y):
        """Return True if the point lies inside the map (0-800 inclusive)."""
        return 0 <= x <= self.width and 0 <= y <= self.height
