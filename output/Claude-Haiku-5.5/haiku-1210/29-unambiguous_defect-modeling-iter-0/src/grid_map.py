"""Grid map describing the 8x8 district of streets and locations.

The district is an 800x800 unit square split into 100x100 cells. Restaurants
and customers sit at cell centers (e.g. 50, 150, ...). Streets run along the
lines where x or y is a multiple of 100. Riders travel on streets using a
50-unit road step so that every road intersection and edge midpoint is a
node of the road graph.
"""

import random

DEFAULT_MAP_SIZE = 800
DEFAULT_CELL_SIZE = 100
DEFAULT_GRID_DIMENSION = 8


class GridMap:
    """Describe the street grid, cell centers and road nodes.

    Attributes:
        map_size (int): Side length of the square map in units.
        cell_size (int): Side length of one grid cell in units.
        grid_dimension (int): Number of cells per row/column.
        road_step (int): Distance between adjacent road nodes (half a cell).
        road_nodes (list[tuple[int, int]]): All road node coordinates.
    """

    def __init__(self, map_size=DEFAULT_MAP_SIZE, cell_size=DEFAULT_CELL_SIZE,
                 grid_dimension=DEFAULT_GRID_DIMENSION):
        """Create a grid map.

        Args:
            map_size (int): Map side length in units.
            cell_size (int): Cell side length in units.
            grid_dimension (int): Cells per row/column.

        Raises:
            ValueError: If the dimensions are inconsistent.
        """
        if map_size != cell_size * grid_dimension:
            raise ValueError("map_size must equal cell_size * grid_dimension")
        if cell_size % 2:
            raise ValueError("cell_size must be an even number")
        self.map_size = map_size
        self.cell_size = cell_size
        self.grid_dimension = grid_dimension
        self.road_step = cell_size // 2
        self.road_nodes = self._build_road_nodes()

    def _build_road_nodes(self):
        """Enumerate every road node on the map.

        Returns:
            list[tuple[int, int]]: Road node coordinates.
        """
        nodes = []
        for x in range(0, self.map_size + 1, self.road_step):
            for y in range(0, self.map_size + 1, self.road_step):
                if self.is_road(x, y):
                    nodes.append((x, y))
        return nodes

    def in_bounds(self, x, y):
        """Check whether a point lies inside the map.

        Args:
            x (int): X coordinate.
            y (int): Y coordinate.

        Returns:
            bool: True if 0 <= x, y <= map_size.
        """
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_road(self, x, y):
        """Check whether a point is a road node.

        A road node lies on a street line (x or y is a multiple of the cell
        size) and is aligned to the road step.

        Args:
            x (int): X coordinate.
            y (int): Y coordinate.

        Returns:
            bool: True if the point is a road node.
        """
        if not self.in_bounds(x, y):
            return False
        if x % self.road_step or y % self.road_step:
            return False
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def snap_to_center(self, x, y):
        """Convert an input coordinate to the center of its grid cell.

        Coordinates are clamped to [0, map_size - 1] before conversion so that
        the value 800 maps to the last cell. Formula:
        ``center = (coord // cell_size) * cell_size + cell_size // 2``.

        Args:
            x (int): Input X coordinate.
            y (int): Input Y coordinate.

        Returns:
            tuple[int, int]: Cell center coordinates.
        """
        x = min(max(int(x), 0), self.map_size - 1)
        y = min(max(int(y), 0), self.map_size - 1)
        center_x = (x // self.cell_size) * self.cell_size + self.cell_size // 2
        center_y = (y // self.cell_size) * self.cell_size + self.cell_size // 2
        return center_x, center_y

    def access_points(self, center_x, center_y):
        """Return the road nodes adjacent to a cell center.

        Args:
            center_x (int): Cell center X coordinate.
            center_y (int): Cell center Y coordinate.

        Returns:
            list[tuple[int, int]]: Road points on the four edges of the cell
            that can be used as pickup/drop-off access points.
        """
        half = self.road_step
        candidates = [
            (center_x - half, center_y),
            (center_x + half, center_y),
            (center_x, center_y - half),
            (center_x, center_y + half),
        ]
        return [point for point in candidates if self.is_road(*point)]

    def neighbors(self, x, y):
        """Yield road nodes directly adjacent to a road node.

        Args:
            x (int): X coordinate of the road node.
            y (int): Y coordinate of the road node.

        Yields:
            tuple[int, int]: Adjacent road node coordinates.
        """
        step = self.road_step
        for dx, dy in ((step, 0), (-step, 0), (0, step), (0, -step)):
            candidate = (x + dx, y + dy)
            if self.is_road(*candidate):
                yield candidate

    def random_road_node(self, rng=None):
        """Pick a random road node.

        Args:
            rng (random.Random | None): Optional random generator.

        Returns:
            tuple[int, int]: A road node coordinate.
        """
        generator = rng if rng is not None else random
        return generator.choice(self.road_nodes)
