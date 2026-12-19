"""Grid geometry for the food delivery map.

The map is an 800x800 coordinate plane split into an 8x8 set of 100x100
cells. Streets run along grid lines (x or y is a multiple of 100).
Restaurant and customer locations sit at cell centers, where both
coordinates satisfy ``value % 100 == 50``.
"""


class Grid:
    """Geometry helper for the simulation map."""

    def __init__(self, width=8, height=8, cell_size=100):
        """Create a grid.

        Args:
            width: Number of cell columns.
            height: Number of cell rows.
            cell_size: Edge length of one cell in map units.
        """
        self.width = int(width)
        self.height = int(height)
        self.cell_size = int(cell_size)
        self.half_cell = self.cell_size // 2
        self.map_width = self.width * self.cell_size
        self.map_height = self.height * self.cell_size

    def is_valid(self, x, y):
        """Return True when (x, y) lies inside the map (bounds inclusive)."""
        return 0 <= x <= self.map_width and 0 <= y <= self.map_height

    def clamp(self, x, y):
        """Clamp a point into the map bounds.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            tuple: The clamped (x, y) pair as integers.
        """
        return (
            max(0, min(int(x), self.map_width)),
            max(0, min(int(y), self.map_height)),
        )

    def to_cell_center(self, x, y):
        """Convert an input coordinate into the center of its grid cell.

        Implements ``center = (value // cell_size) * cell_size + half_cell``.
        Out-of-range values are clamped first, so the far boundary (800)
        maps to the last cell.

        Args:
            x: Input X coordinate.
            y: Input Y coordinate.

        Returns:
            tuple: Cell-center (x, y) as integers.
        """
        x = max(0, min(int(x), self.map_width - 1))
        y = max(0, min(int(y), self.map_height - 1))
        col = x // self.cell_size
        row = y // self.cell_size
        return (
            col * self.cell_size + self.half_cell,
            row * self.cell_size + self.half_cell,
        )

    def is_road(self, x, y):
        """Return True when the point lies on a street (a grid line)."""
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_cell_center(self, x, y):
        """Return True when the point is a cell center (location point)."""
        return x % self.cell_size == self.half_cell and y % self.cell_size == self.half_cell

    def snap_to_lattice(self, x, y):
        """Snap a point to the nearest half-cell lattice point.

        The lattice contains every street point and every cell center.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            tuple: Snapped and clamped (x, y).
        """
        step = self.half_cell
        snapped_x = int(round(x / step)) * step
        snapped_y = int(round(y / step)) * step
        return self.clamp(snapped_x, snapped_y)
