"""Coordinate system helpers for the food delivery dispatch simulator.

The map is an 800x800 unit plane divided into an 8x8 grid of 100x100 cells.
Lines whose x or y coordinate is a multiple of 100 are streets (roads).
Points at integer hundreds are intersections where restaurants and customers
are located.
"""

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = 8
MIN_COORD = 0
MAX_COORD = MAP_SIZE


def clamp(value, low, high):
    """Clamp ``value`` into the closed interval ``[low, high]``."""
    return max(low, min(high, value))


def is_valid_coordinate(value):
    """Return True if ``value`` is an integer (not bool) in ``[0, 800]``."""
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and MIN_COORD <= value <= MAX_COORD
    )


def grid_index(value):
    """Return the grid cell index (0-7) containing coordinate ``value``."""
    return clamp(value // CELL_SIZE, 0, GRID_DIM - 1)


def grid_center(value):
    """Return the centre coordinate of the grid cell containing ``value``.

    Implements ``center = (grid // 100) * 100 + 50``.
    """
    return grid_index(value) * CELL_SIZE + CELL_SIZE // 2


def snap_to_intersection(value):
    """Snap a raw coordinate to the nearest street intersection (multiple of 100).

    The result is clamped to the map bounds so abnormal input is tolerated.
    """
    snapped = (value + CELL_SIZE // 2) // CELL_SIZE * CELL_SIZE
    return clamp(snapped, MIN_COORD, MAX_COORD)


def is_road_point(x, y):
    """Return True if the point lies on a street (x or y is a grid line)."""
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def manhattan(a, b):
    """Return the Manhattan distance between two ``(x, y)`` points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class GridMap:
    """Description of the 8x8 grid map and its street layout."""

    def __init__(self, width=MAP_SIZE, height=MAP_SIZE, cell_size=CELL_SIZE):
        """Create a grid map.

        Args:
            width: Map width in units.
            height: Map height in units.
            cell_size: Size of one grid cell in units.
        """
        self.width = width
        self.height = height
        self.cell_size = cell_size

    @property
    def columns(self):
        """Number of grid cells along the x axis."""
        return self.width // self.cell_size

    @property
    def rows(self):
        """Number of grid cells along the y axis."""
        return self.height // self.cell_size

    def contains(self, x, y):
        """Return True if ``(x, y)`` lies within the map bounds."""
        return 0 <= x <= self.width and 0 <= y <= self.height

    def is_road(self, x, y):
        """Return True if ``(x, y)`` lies on a street."""
        return is_road_point(x, y)

    def intersections(self):
        """Return every intersection point of the grid as a list of tuples."""
        return [
            (cx * self.cell_size, cy * self.cell_size)
            for cx in range(self.columns + 1)
            for cy in range(self.rows + 1)
        ]
