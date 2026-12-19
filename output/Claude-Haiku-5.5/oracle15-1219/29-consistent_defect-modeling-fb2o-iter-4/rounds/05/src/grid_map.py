"""Grid map geometry for the 800x800 unit delivery area (8x8 cells).

Points whose coordinates are multiples of the cell size lie on streets.
Restaurant and customer locations are placed at cell top-left corners,
which are street intersections.
"""

from typing import Tuple

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = MAP_SIZE // CELL_SIZE


class GridMap:
    """Describes the street grid and provides coordinate helpers."""

    def __init__(self, map_size: int = MAP_SIZE, cell_size: int = CELL_SIZE) -> None:
        """Create a grid map.

        Args:
            map_size: Side length of the square map in units.
            cell_size: Side length of one grid cell in units.

        Raises:
            ValueError: If the sizes are not a valid combination.
        """
        if map_size <= 0 or cell_size <= 0 or map_size % cell_size != 0:
            raise ValueError("map_size must be a positive multiple of cell_size")
        self.map_size = map_size
        self.cell_size = cell_size
        self.grid_dimension = map_size // cell_size

    def clamp(self, value: int) -> int:
        """Clamp a coordinate into the map range ``[0, map_size]``.

        Args:
            value: Coordinate value.

        Returns:
            The clamped integer coordinate.
        """
        return max(0, min(self.map_size, int(value)))

    def to_cell_top_left(self, x: int, y: int) -> Tuple[int, int]:
        """Convert a point to the top-left corner of its grid cell.

        Points outside the map are clamped first, and the cell index is
        limited to the last row/column.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            Tuple ``(left, top)`` of the cell's top-left corner.
        """
        max_index = self.grid_dimension - 1
        col = min(self.clamp(x) // self.cell_size, max_index)
        row = min(self.clamp(y) // self.cell_size, max_index)
        return col * self.cell_size, row * self.cell_size

    def cell_center(self, x: int, y: int) -> Tuple[int, int]:
        """Return the center point of the cell containing ``(x, y)``.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            Tuple ``(center_x, center_y)``.
        """
        left, top = self.to_cell_top_left(x, y)
        half = self.cell_size // 2
        return left + half, top + half

    def is_valid_point(self, x: int, y: int) -> bool:
        """Return True when the point lies inside the map.

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_road(self, x: int, y: int) -> bool:
        """Return True when the point lies on a street grid line.

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_intersection(self, x: int, y: int) -> bool:
        """Return True when the point is a street intersection.

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return x % self.cell_size == 0 and y % self.cell_size == 0
