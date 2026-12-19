"""Grid map model for the 800x800 unit delivery area.

The map is divided into an 8x8 grid of 100x100 cells. Streets (roads) lie on
grid lines whose x or y coordinate is a multiple of 100. Restaurants and
customers are located at cell centres (x and y equal to 50 modulo 100).
Road-network nodes are spaced ROAD_STEP (50) units apart.
"""

from typing import List, Tuple

import config

Point = Tuple[int, int]


class Map:
    """Grid map with street network and cell-centre helpers.

    Attributes:
        width: Map width in units.
        height: Map height in units.
        cell_size: Edge length of one grid cell in units.
        cols: Number of cell columns.
        rows: Number of cell rows.
        step: Spacing between road-network nodes in units.
    """

    def __init__(self,
                 width: int = config.MAP_SIZE,
                 height: int = config.MAP_SIZE,
                 cell_size: int = config.CELL_SIZE) -> None:
        self.width = width
        self.height = height
        self.cell_size = cell_size
        self.cols = width // cell_size
        self.rows = height // cell_size
        self.step = config.ROAD_STEP

    def in_bounds(self, x: int, y: int) -> bool:
        """Return True when the point lies inside the map (inclusive edges)."""
        return 0 <= x <= self.width and 0 <= y <= self.height

    def cell_index(self, x: int, y: int) -> Tuple[int, int]:
        """Return the (column, row) of the cell containing a coordinate.

        Out-of-range values are clamped to the nearest valid cell, so an
        input of 800 maps to the last cell.
        """
        col = min(max(int(x), 0) // self.cell_size, self.cols - 1)
        row = min(max(int(y), 0) // self.cell_size, self.rows - 1)
        return col, row

    def cell_center(self, x: int, y: int) -> Point:
        """Return the centre point of the cell containing (x, y).

        Uses ``center = (grid // 100) * 100 + 50`` per axis.
        """
        col, row = self.cell_index(x, y)
        half = self.cell_size // 2
        return col * self.cell_size + half, row * self.cell_size + half

    def is_road(self, x: int, y: int) -> bool:
        """Return True when (x, y) lies on a street inside the map."""
        if not self.in_bounds(x, y):
            return False
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def road_access(self, center: Point) -> Point:
        """Return the street point directly above a cell centre.

        This is the road node from which a rider serves the restaurant or
        customer located at ``center``.
        """
        cx, cy = center
        return cx, cy - self.cell_size // 2

    def intersections(self) -> List[Point]:
        """Return all street intersections (both coordinates multiples of 100)."""
        points: List[Point] = []
        for x in range(0, self.width + 1, self.cell_size):
            for y in range(0, self.height + 1, self.cell_size):
                points.append((x, y))
        return points

    def road_nodes(self) -> List[Point]:
        """Return every road-network node in row-major order."""
        nodes: List[Point] = []
        for x in range(0, self.width + 1, self.step):
            for y in range(0, self.height + 1, self.step):
                if self.is_road(x, y):
                    nodes.append((x, y))
        return nodes

    def neighbors(self, node: Point) -> List[Point]:
        """Return road nodes reachable in one step (along a street)."""
        x, y = node
        result: List[Point] = []
        for dx, dy in ((self.step, 0), (-self.step, 0), (0, self.step), (0, -self.step)):
            nx, ny = x + dx, y + dy
            if self.is_road(nx, ny) and self.is_road(x, y):
                result.append((nx, ny))
        return result
