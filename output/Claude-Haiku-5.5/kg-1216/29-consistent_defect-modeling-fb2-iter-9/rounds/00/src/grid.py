"""Grid geometry helpers: locations, the 8x8 grid map, routes and distances.

The map is 800x800 units and is divided into 8x8 cells of 100x100 units.
Streets lie on grid lines (coordinates that are multiples of the cell size).
"""

import math
from dataclasses import dataclass, field

MAP_SIZE = 800
CELL_SIZE = 100


@dataclass(frozen=True)
class Location:
    """An integer point on the map.

    Attributes:
        x: Horizontal coordinate.
        y: Vertical coordinate.
    """

    x: int
    y: int

    def as_tuple(self):
        """Return the location as an ``(x, y)`` tuple."""
        return (self.x, self.y)


@dataclass
class Route:
    """A planned route made of axis-aligned waypoints.

    Attributes:
        waypoints: Ordered list of ``Location`` objects, starting at the
            origin of the route.
        total_distance: Total Manhattan length of the route in units.
    """

    waypoints: list = field(default_factory=list)
    total_distance: int = 0


class GridMap:
    """The 800x800 unit map divided into 100x100 unit grid cells.

    Attributes:
        map_size: Edge length of the map in units.
        cell_size: Edge length of a grid cell in units.
        grid_dimension: Number of cells along one edge (8).
    """

    def __init__(self, map_size=MAP_SIZE, cell_size=CELL_SIZE):
        """Create a grid map.

        Args:
            map_size: Edge length of the map in units.
            cell_size: Edge length of one grid cell in units.

        Raises:
            ValueError: If the sizes are not positive or do not divide evenly.
        """
        if map_size <= 0 or cell_size <= 0 or map_size % cell_size != 0:
            raise ValueError("Invalid map or cell size.")
        self.map_size = map_size
        self.cell_size = cell_size
        self.grid_dimension = map_size // cell_size

    def contains(self, x, y):
        """Return True if ``(x, y)`` lies inside the map (inclusive)."""
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_street(self, x, y):
        """Return True if the point lies on a street (a grid line)."""
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def clamp(self, value):
        """Clamp a coordinate into the range ``[0, map_size]``."""
        return max(0, min(self.map_size, int(value)))

    def cell_origin(self, x, y):
        """Return the top-left corner of the grid cell containing ``(x, y)``.

        Coordinates outside the map are clamped first. Because the map edge
        (800) is itself a grid line, the result is always within the map.

        Args:
            x: Horizontal input coordinate.
            y: Vertical input coordinate.

        Returns:
            A tuple ``(origin_x, origin_y)`` of integers.
        """
        cs = self.cell_size
        origin_x = min((self.clamp(x) // cs) * cs, self.map_size)
        origin_y = min((self.clamp(y) // cs) * cs, self.map_size)
        return (origin_x, origin_y)

    def cell_center(self, x, y):
        """Return the center point of the grid cell containing ``(x, y)``.

        Implements ``center_x = (grid_x // 100) * 100 + 50``.

        Args:
            x: Horizontal coordinate.
            y: Vertical coordinate.

        Returns:
            A tuple ``(center_x, center_y)``.
        """
        cs = self.cell_size
        last = self.grid_dimension - 1
        cell_x = min(self.clamp(x) // cs, last)
        cell_y = min(self.clamp(y) // cs, last)
        return (cell_x * cs + cs // 2, cell_y * cs + cs // 2)

    def cell_index(self, x, y):
        """Return the ``(column, row)`` index of the cell containing a point."""
        last = self.grid_dimension - 1
        return (
            min(self.clamp(x) // self.cell_size, last),
            min(self.clamp(y) // self.cell_size, last),
        )


def manhattan(p, q):
    """Return the Manhattan distance between two ``(x, y)`` points."""
    return abs(p[0] - q[0]) + abs(p[1] - q[1])


def euclidean(p, q):
    """Return the Euclidean distance between two ``(x, y)`` points."""
    return math.hypot(p[0] - q[0], p[1] - q[1])
