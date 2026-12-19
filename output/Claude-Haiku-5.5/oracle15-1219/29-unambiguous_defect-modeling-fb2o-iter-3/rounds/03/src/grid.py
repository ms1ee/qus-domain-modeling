"""Grid map model for the 800x800 unit city.

Points whose two coordinates are both multiples of the cell size are
restaurant/customer locations (street intersections). Every other point on a
street is a road point: a rider can be placed on any of them.
"""

from dataclasses import dataclass
from typing import List, Optional, Tuple

import config

Point = Tuple[int, int]


@dataclass
class GridCell:
    """One 100x100 unit cell of the grid map.

    Attributes:
        row: Row index (0 at the bottom).
        column: Column index (0 at the left).
        center_x: Centre x coordinate, ``column * cell_size + cell_size // 2``.
        center_y: Centre y coordinate, ``row * cell_size + cell_size // 2``.
        cell_type: Descriptive type of the cell.
    """

    row: int
    column: int
    center_x: int
    center_y: int
    cell_type: str = "block"


class GridMap:
    """Discrete representation of the city grid, its streets and road points."""

    def __init__(
        self,
        rows: Optional[int] = None,
        columns: Optional[int] = None,
        cell_size: Optional[int] = None,
    ) -> None:
        """Build the grid.

        Args:
            rows: Number of cell rows (defaults to ``config.GRID_SIZE``).
            columns: Number of cell columns (defaults to ``config.GRID_SIZE``).
            cell_size: Edge length of a cell in units (defaults to ``config.CELL_SIZE``).
        """
        self.rows = config.GRID_SIZE if rows is None else rows
        self.columns = config.GRID_SIZE if columns is None else columns
        self.cell_size = config.CELL_SIZE if cell_size is None else cell_size
        self.map_size = config.MAP_SIZE
        self.cells: List[GridCell] = []
        half = self.cell_size // 2
        for row in range(self.rows):
            for col in range(self.columns):
                self.cells.append(
                    GridCell(
                        row=row,
                        column=col,
                        center_x=col * self.cell_size + half,
                        center_y=row * self.cell_size + half,
                    )
                )
        step = self.cell_size
        self._intersections: List[Point] = [
            (x, y)
            for y in range(0, self.map_size + 1, step)
            for x in range(0, self.map_size + 1, step)
        ]
        # Road points: midpoints of street segments between neighbouring
        # intersections, restricted to interior streets (not on the map edge).
        # Their coordinates are not both multiples of the cell size, so they
        # are roads rather than locations.
        road_points: List[Point] = []
        for y in range(step, self.map_size, step):
            for x in range(0, self.map_size, step):
                road_points.append((x + half, y))
        for x in range(step, self.map_size, step):
            for y in range(0, self.map_size, step):
                road_points.append((x, y + half))
        # Order road points from the map centre outwards so that riders start
        # in central, suitable street locations.
        centre = self.map_size // 2
        self._road_points: List[Point] = sorted(
            road_points,
            key=lambda p: (abs(p[0] - centre) + abs(p[1] - centre), p),
        )

    def cell_at(self, x: int, y: int) -> GridCell:
        """Return the cell containing point ``(x, y)``, clamped to the map.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            The matching :class:`GridCell`.
        """
        col = min(max(int(x) // self.cell_size, 0), self.columns - 1)
        row = min(max(int(y) // self.cell_size, 0), self.rows - 1)
        return self.cells[row * self.columns + col]

    def snap(self, value: int) -> int:
        """Snap a single coordinate to the nearest street intersection line.

        Values are clamped to ``[0, map_size]`` first, so abnormal input is
        handled gracefully.

        Args:
            value: Raw coordinate.

        Returns:
            A multiple of ``cell_size`` within the map bounds.
        """
        v = min(max(int(value), 0), self.map_size)
        snapped = ((v + self.cell_size // 2) // self.cell_size) * self.cell_size
        return min(snapped, self.map_size)

    def in_bounds(self, x: int, y: int) -> bool:
        """Return True when ``(x, y)`` lies inside the map."""
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_intersection(self, x: int, y: int) -> bool:
        """Return True when ``(x, y)`` is a location (both coordinates multiples of the cell size)."""
        return (
            self.in_bounds(x, y)
            and x % self.cell_size == 0
            and y % self.cell_size == 0
        )

    def is_road(self, x: int, y: int) -> bool:
        """Return True when ``(x, y)`` lies on a street (grid line)."""
        return self.in_bounds(x, y) and (x % self.cell_size == 0 or y % self.cell_size == 0)

    def intersections(self) -> List[Point]:
        """Return all street intersections in row-major order."""
        return list(self._intersections)

    def spawn_point(self, index: int) -> Point:
        """Return a central interior road point (not a location) for a starting position.

        Args:
            index: Arbitrary index; wrapped around the number of road points.

        Returns:
            A point on an interior street that is not an intersection.
        """
        points = self._road_points
        return points[int(index) % len(points)]
