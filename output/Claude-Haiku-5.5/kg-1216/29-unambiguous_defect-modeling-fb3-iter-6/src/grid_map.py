"""Coordinate grid specification: an 800x800 map divided into 8x8 cells."""

from typing import Tuple

Point = Tuple[int, int]


class GridMap:
    """Describes the map geometry and coordinate conversion rules.

    Streets run along lines whose x or y coordinate is a multiple of the
    cell size. Restaurant and customer locations sit at cell centers.
    """

    def __init__(self, map_size: int = 800, cell_size: int = 100) -> None:
        """Create a grid description.

        Args:
            map_size: Width/height of the square map in units.
            cell_size: Width/height of one grid cell in units.

        Raises:
            ValueError: If the cell size is invalid or does not divide the map.
        """
        if cell_size <= 0 or map_size <= 0 or map_size % cell_size != 0:
            raise ValueError("Map size must be a positive multiple of the cell size.")
        self.map_size = map_size
        self.cell_size = cell_size
        self.grid_dimension = map_size // cell_size

    def is_valid_coordinate(self, value: int) -> bool:
        """Return True if the value lies within the map bounds (0..map_size)."""
        return 0 <= value <= self.map_size

    def clamp(self, value: int) -> int:
        """Clamp a coordinate into the map bounds."""
        return min(max(int(value), 0), self.map_size)

    def cell_index(self, value: int) -> int:
        """Return the index of the cell containing the coordinate."""
        return min(self.clamp(value), self.map_size - 1) // self.cell_size

    def cell_center(self, value: int) -> int:
        """Convert a coordinate to the center of its cell along one axis.

        Implements ``center = (value // 100) * 100 + 50`` with boundary handling.
        """
        return self.cell_index(value) * self.cell_size + self.cell_size // 2

    def access_point(self, x: int, y: int) -> Point:
        """Return the street intersection (cell corner) used to reach a location.

        Args:
            x: Raw x coordinate of the location.
            y: Raw y coordinate of the location.

        Returns:
            The top-left street intersection of the cell containing (x, y).
        """
        return (self.cell_index(x) * self.cell_size, self.cell_index(y) * self.cell_size)

    def is_street_coordinate(self, value: int) -> bool:
        """Return True if a single coordinate lies on a grid street line."""
        return value % self.cell_size == 0

    def nearest_street_line(self, value: int) -> int:
        """Snap a coordinate to the nearest street line inside the map."""
        snapped = round(self.clamp(value) / self.cell_size) * self.cell_size
        return min(max(snapped, 0), self.map_size)
