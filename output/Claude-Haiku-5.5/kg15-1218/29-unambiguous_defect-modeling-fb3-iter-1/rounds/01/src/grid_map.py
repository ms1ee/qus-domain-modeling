"""Grid geometry for the 800x800 delivery area.

The map is divided into an 8x8 grid of 100x100 cells. Streets lie on the
lines where x or y is a multiple of 100. Intersections (points where both
coordinates are multiples of 100) are the restaurant, customer and rider
stopping points.
"""

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = 8


def manhattan(a, b):
    """Return the Manhattan distance between two (x, y) points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class GridMap:
    """Describes the street grid and provides coordinate helpers."""

    def __init__(self, map_size=MAP_SIZE, cell_size=CELL_SIZE,
                 grid_dimension=GRID_DIMENSION):
        """Create a grid map.

        Args:
            map_size: Side length of the square map in units.
            cell_size: Side length of one grid cell in units.
            grid_dimension: Number of cells along each axis.
        """
        self.map_size = map_size
        self.cell_size = cell_size
        self.grid_dimension = grid_dimension

    def in_bounds(self, x, y):
        """Return True if (x, y) lies inside the map (inclusive bounds)."""
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_road(self, x, y):
        """Return True if (x, y) lies on a street (a grid line)."""
        return self.in_bounds(x, y) and (
            x % self.cell_size == 0 or y % self.cell_size == 0)

    def is_intersection(self, x, y):
        """Return True if (x, y) is a street intersection / location point."""
        return self.in_bounds(x, y) and (
            x % self.cell_size == 0 and y % self.cell_size == 0)

    def snap(self, value):
        """Snap a coordinate to the nearest grid line, clamped to the map.

        Args:
            value: Integer coordinate in the range 0-map_size.

        Returns:
            The nearest multiple of ``cell_size`` within the map.
        """
        half = self.cell_size // 2
        snapped = ((value + half) // self.cell_size) * self.cell_size
        return max(0, min(self.map_size, snapped))

    def cell_center(self, value):
        """Return the centre coordinate of the cell containing ``value``.

        Implements ``center = (value // 100) * 100 + 50`` with the cell index
        clamped to the last cell of the grid.
        """
        index = min(value // self.cell_size, self.grid_dimension - 1)
        return index * self.cell_size + self.cell_size // 2

    def intersections(self):
        """Return every intersection point as a list of (x, y) tuples."""
        step = self.cell_size
        return [(x, y)
                for x in range(0, self.map_size + 1, step)
                for y in range(0, self.map_size + 1, step)]

    def neighbors(self, node):
        """Return the adjacent intersections reachable along one street.

        Args:
            node: An (x, y) intersection tuple.

        Returns:
            A list of neighbouring intersection tuples inside the map.
        """
        x, y = node
        step = self.cell_size
        result = []
        for dx, dy in ((step, 0), (-step, 0), (0, step), (0, -step)):
            candidate = (x + dx, y + dy)
            if self.is_intersection(*candidate):
                result.append(candidate)
        return result
