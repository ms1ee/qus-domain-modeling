"""Grid map definitions for the 800x800 unit city map.

The map is split into an 8x8 grid of 100x100 unit cells. Points whose
coordinates are both multiples of 100 are street intersections, which are
used as restaurant and customer locations. Any point whose x or y coordinate
is a multiple of 100 lies on a street (a road). Riders only travel on roads.
"""

from dataclasses import dataclass

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = 8
MIN_COORDINATE = 0
MAX_COORDINATE = MAP_SIZE


def clamp(value, low=MIN_COORDINATE, high=MAX_COORDINATE):
    """Clamp a value to the inclusive range ``[low, high]``.

    Args:
        value: Number to clamp.
        low: Lower bound.
        high: Upper bound.

    Returns:
        The clamped value.
    """
    return max(low, min(high, value))


def snap_to_location(value):
    """Snap a raw coordinate to the nearest street intersection.

    Values outside the map are clamped to ``[0, 800]`` first. The result is
    always a multiple of 100 within the map.

    Args:
        value: Raw coordinate (int or float).

    Returns:
        Integer coordinate that is a multiple of ``CELL_SIZE``.
    """
    value = clamp(int(value))
    snapped = ((value + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE
    return clamp(snapped)


def is_location(x, y):
    """Return True if the point is a restaurant/customer location.

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        True when both coordinates are multiples of 100.
    """
    return x % CELL_SIZE == 0 and y % CELL_SIZE == 0


def is_road(x, y):
    """Return True if the point lies on a street.

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        True when x or y is a multiple of 100 and the point is on the map.
    """
    on_map = MIN_COORDINATE <= x <= MAX_COORDINATE and \
        MIN_COORDINATE <= y <= MAX_COORDINATE
    return on_map and (x % CELL_SIZE == 0 or y % CELL_SIZE == 0)


def manhattan(a, b):
    """Return the Manhattan distance between two points.

    Args:
        a: Tuple ``(x, y)``.
        b: Tuple ``(x, y)``.

    Returns:
        Sum of absolute differences of the coordinates.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def cell_index(x, y):
    """Return the grid cell index ``(grid_x, grid_y)`` containing a point.

    Args:
        x: X coordinate in ``[0, 800]``.
        y: Y coordinate in ``[0, 800]``.

    Returns:
        Tuple of cell indices in ``[0, 7]``.
    """
    gx = min(max(int(x) // CELL_SIZE, 0), GRID_DIMENSION - 1)
    gy = min(max(int(y) // CELL_SIZE, 0), GRID_DIMENSION - 1)
    return gx, gy


def cell_center(x, y):
    """Return the center point of the cell containing ``(x, y)``.

    Implements ``center_x = (grid_x // 100) * 100 + 50``.

    Args:
        x: X coordinate.
        y: Y coordinate.

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    return (int(x) // CELL_SIZE) * CELL_SIZE + CELL_SIZE // 2, \
        (int(y) // CELL_SIZE) * CELL_SIZE + CELL_SIZE // 2


def all_locations():
    """Return every street intersection on the map.

    Returns:
        List of ``(x, y)`` tuples (81 points for an 8x8 grid).
    """
    return [(gx * CELL_SIZE, gy * CELL_SIZE)
            for gx in range(GRID_DIMENSION + 1)
            for gy in range(GRID_DIMENSION + 1)]


@dataclass
class GridCell:
    """One 100x100 cell of the map.

    Attributes:
        grid_x: Column index in ``[0, 7]``.
        grid_y: Row index in ``[0, 7]``.
        center_x: X coordinate of the cell center.
        center_y: Y coordinate of the cell center.
        is_road: True if the cell is bounded by streets.
        is_location: True if the cell's bottom-left corner is an intersection.
    """

    grid_x: int
    grid_y: int
    center_x: int
    center_y: int
    is_road: bool = True
    is_location: bool = False


class GridMap:
    """The 8x8 grid of cells representing the 800x800 map."""

    def __init__(self):
        """Build all 64 grid cells."""
        self.map_size = MAP_SIZE
        self.cell_size = CELL_SIZE
        self.dimension = GRID_DIMENSION
        self.cells = {}
        for gx in range(GRID_DIMENSION):
            for gy in range(GRID_DIMENSION):
                corner_x = gx * CELL_SIZE
                corner_y = gy * CELL_SIZE
                self.cells[(gx, gy)] = GridCell(
                    grid_x=gx,
                    grid_y=gy,
                    center_x=corner_x + CELL_SIZE // 2,
                    center_y=corner_y + CELL_SIZE // 2,
                    is_road=True,
                    is_location=is_location(corner_x, corner_y),
                )

    def cell_at(self, grid_x, grid_y):
        """Return the cell at the given indices.

        Args:
            grid_x: Column index.
            grid_y: Row index.

        Returns:
            The ``GridCell`` or ``None`` if the indices are out of range.
        """
        return self.cells.get((grid_x, grid_y))

    def contains(self, x, y):
        """Return True if a point lies inside the map bounds.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            Boolean result.
        """
        return MIN_COORDINATE <= x <= MAX_COORDINATE and \
            MIN_COORDINATE <= y <= MAX_COORDINATE
