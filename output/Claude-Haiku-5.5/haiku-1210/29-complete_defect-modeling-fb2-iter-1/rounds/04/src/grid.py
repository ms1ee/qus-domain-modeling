"""Grid model for the 800x800 map divided into an 8x8 array of cells.

Street lines run through the cell centres (x or y equal to
``CELL_SIZE // 2 + k * CELL_SIZE``), so riders always travel on streets.
"""

from config import MAP_SIZE, CELL_SIZE, GRID_DIMENSION, CELL_CENTER_OFFSET


class Cell:
    """A single 100x100 map cell.

    Attributes:
        grid_x: Column index (0-7).
        grid_y: Row index (0-7).
        center_x: X coordinate of the cell centre.
        center_y: Y coordinate of the cell centre.
    """

    def __init__(self, grid_x, grid_y):
        """Create a cell at the given grid indices.

        Args:
            grid_x: Column index.
            grid_y: Row index.
        """
        self.grid_x = grid_x
        self.grid_y = grid_y
        self.center_x = grid_x * CELL_SIZE + CELL_CENTER_OFFSET
        self.center_y = grid_y * CELL_SIZE + CELL_CENTER_OFFSET


class Grid:
    """The 8x8 grid that backs the simulation map.

    Attributes:
        map_size: Map side length in units (800).
        cell_size: Cell side length in units (100).
        dimension: Number of cells per side (8).
        cells: 2-D list indexed as ``cells[row][column]``.
    """

    def __init__(self):
        """Build the grid and all 64 cells."""
        self.map_size = MAP_SIZE
        self.cell_size = CELL_SIZE
        self.dimension = GRID_DIMENSION
        self.cells = [
            [Cell(col, row) for col in range(GRID_DIMENSION)]
            for row in range(GRID_DIMENSION)
        ]

    @staticmethod
    def validate_coordinate(value):
        """Validate a single map coordinate.

        Args:
            value: Candidate coordinate.

        Returns:
            The validated integer coordinate.

        Raises:
            TypeError: If the value is not an integer.
            ValueError: If the value is outside 0-800.
        """
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"coordinate must be an integer, got {value!r}")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(f"coordinate {value} is outside the 0-{MAP_SIZE} range")
        return value

    @staticmethod
    def cell_index(value):
        """Return the grid index (0-7) that contains a coordinate.

        Coordinates equal to the far map edge (800) belong to the last cell.

        Args:
            value: Map coordinate.

        Returns:
            Grid index along one axis.
        """
        Grid.validate_coordinate(value)
        return min(value // CELL_SIZE, GRID_DIMENSION - 1)

    @staticmethod
    def center_of(value):
        """Snap a coordinate to the centre of its cell.

        Implements ``center = (grid // 100) * 100 + 50``.

        Args:
            value: Map coordinate.

        Returns:
            Centre coordinate of the containing cell.
        """
        return Grid.cell_index(value) * CELL_SIZE + CELL_CENTER_OFFSET

    @staticmethod
    def to_center_point(x, y):
        """Snap a point to its containing cell centre.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            Tuple ``(center_x, center_y)``.
        """
        return (Grid.center_of(x), Grid.center_of(y))

    def cell_at(self, x, y):
        """Return the Cell object containing the point.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            The matching Cell.
        """
        return self.cells[Grid.cell_index(y)][Grid.cell_index(x)]

    @staticmethod
    def is_street_point(x, y):
        """Return True if the point lies on a street line.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            True when x or y lies on a grid street line.
        """
        return x % CELL_SIZE == CELL_CENTER_OFFSET or y % CELL_SIZE == CELL_CENTER_OFFSET
