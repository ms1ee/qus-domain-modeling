"""Grid map definitions for the 800x800 unit delivery district.

The district is divided into 8x8 cells of 100x100 units. Points whose
coordinates are both multiples of 100 are intersections (restaurant and
customer locations); lines whose x or y is a multiple of 100 are streets.
"""

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = 8


class GridMap:
    """Describes the coordinate system and the street/intersection layout."""

    def __init__(self, map_size=MAP_SIZE, cell_size=CELL_SIZE,
                 grid_dimension=GRID_DIMENSION):
        """Create a grid map.

        Args:
            map_size: Side length of the square map in units.
            cell_size: Side length of one grid cell in units.
            grid_dimension: Number of cells per side.
        """
        self.map_size = map_size
        self.cell_size = cell_size
        self.grid_dimension = grid_dimension

    def is_within_map(self, x, y):
        """Return True if (x, y) lies inside the map boundaries."""
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_street(self, x, y):
        """Return True if (x, y) lies on a street (a grid line)."""
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_intersection(self, x, y):
        """Return True if (x, y) is a street intersection."""
        return x % self.cell_size == 0 and y % self.cell_size == 0

    def to_grid_corner(self, value):
        """Snap a single coordinate to the top-left corner of its cell.

        Values outside [0, map_size] are clamped first, so inputs in the
        extended validation range (0-1000) map onto the 800-unit map.

        Args:
            value: Raw coordinate value.

        Returns:
            Integer multiple of ``cell_size`` in [0, map_size].
        """
        clamped = min(max(int(value), 0), self.map_size)
        return (clamped // self.cell_size) * self.cell_size

    def to_grid_point(self, x, y):
        """Snap a point to the top-left corner of its grid cell.

        Args:
            x: Raw x coordinate.
            y: Raw y coordinate.

        Returns:
            Tuple ``(grid_x, grid_y)``.
        """
        return self.to_grid_corner(x), self.to_grid_corner(y)

    def cell_index(self, x, y):
        """Return the (column, row) index of the cell containing (x, y)."""
        col = min(max(int(x) // self.cell_size, 0), self.grid_dimension - 1)
        row = min(max(int(y) // self.cell_size, 0), self.grid_dimension - 1)
        return col, row
