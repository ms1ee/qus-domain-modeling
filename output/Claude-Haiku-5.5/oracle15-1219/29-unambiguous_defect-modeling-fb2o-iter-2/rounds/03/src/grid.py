"""Grid map model for the 800x800 city (8x8 cells of 100x100 units).

Conventions:

* Street lines are the grid lines: points where ``x % 100 == 0`` or
  ``y % 100 == 0``. Riders only travel along these lines.
* Intersections are points where both coordinates are multiples of 100.
* Restaurant and customer locations are cell centres, computed with
  ``center = (value // 100) * 100 + 50``. Each cell centre is surrounded by
  four intersections (its corners), which are used as access points.
* Riders are spawned on road points inside a cell: neither coordinate is an
  integer hundred, and the point is not a restaurant or customer location.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

import config


@dataclass(frozen=True)
class Location:
    """An immutable integer point on the city map.

    Attributes:
        x: Horizontal coordinate in units (0-800).
        y: Vertical coordinate in units (0-800).
    """

    x: int
    y: int

    def manhattan(self, other: "Location") -> int:
        """Return the Manhattan distance to ``other``.

        Args:
            other: Target location.

        Returns:
            ``|dx| + |dy|`` as an integer.
        """
        return abs(self.x - other.x) + abs(self.y - other.y)

    def to_list(self) -> List[int]:
        """Return the point as ``[x, y]``."""
        return [self.x, self.y]

    def to_dict(self) -> dict:
        """Return a JSON-serialisable representation."""
        return {"x": self.x, "y": self.y}


@dataclass
class GridCell:
    """One 100x100 cell of the map.

    Attributes:
        grid_x: Column index (0-based).
        grid_y: Row index (0-based).
        is_road: True when the cell is bounded by streets.
        is_point_of_interest: True when the cell centre is a restaurant or
            customer location.
    """

    grid_x: int
    grid_y: int
    is_road: bool = True
    is_point_of_interest: bool = True


class GridMap:
    """Coordinate system and cell layout of the city."""

    def __init__(
        self,
        map_size: int | None = None,
        cell_size: int | None = None,
        grid_dimension: int | None = None,
    ) -> None:
        """Create the grid.

        Args:
            map_size: Side length of the map in units (default 800).
            cell_size: Side length of one cell in units (default 100).
            grid_dimension: Number of cells per side (default 8).
        """
        self.map_size = int(map_size or config.MAP_SIZE)
        self.cell_size = int(cell_size or config.CELL_SIZE)
        self.grid_dimension = int(grid_dimension or config.GRID_DIMENSION)
        self.cells = [
            [GridCell(gx, gy) for gx in range(self.grid_dimension)]
            for gy in range(self.grid_dimension)
        ]

    def snap_coordinate(self, value: int) -> int:
        """Convert a raw coordinate to the centre of its cell.

        Out-of-range values are clamped into the map first, so 800 maps to
        the centre of the last cell (750).

        Args:
            value: Raw integer coordinate.

        Returns:
            Cell-centre coordinate ``(v // cell) * cell + cell // 2``.
        """
        clamped = max(0, min(self.map_size - 1, int(value)))
        return (clamped // self.cell_size) * self.cell_size + self.cell_size // 2

    def snap_location(self, x: int, y: int) -> Location:
        """Snap both coordinates to a cell centre.

        Args:
            x: Raw horizontal coordinate.
            y: Raw vertical coordinate.

        Returns:
            The snapped :class:`Location`.
        """
        return Location(self.snap_coordinate(x), self.snap_coordinate(y))

    def cell_center(self, grid_x: int, grid_y: int) -> Location:
        """Return the centre point of the cell at ``(grid_x, grid_y)``.

        Args:
            grid_x: Column index (0-based).
            grid_y: Row index (0-based).

        Returns:
            Centre location of the cell.
        """
        half = self.cell_size // 2
        return Location(grid_x * self.cell_size + half, grid_y * self.cell_size + half)

    def is_intersection(self, loc: Location) -> bool:
        """Return True when both coordinates lie on grid lines."""
        return loc.x % self.cell_size == 0 and loc.y % self.cell_size == 0

    def is_on_road(self, loc: Location) -> bool:
        """Return True when the point lies on a street line."""
        return loc.x % self.cell_size == 0 or loc.y % self.cell_size == 0

    def is_point_of_interest(self, loc: Location) -> bool:
        """Return True when the point is a cell centre."""
        half = self.cell_size // 2
        return loc.x % self.cell_size == half and loc.y % self.cell_size == half

    def in_bounds(self, loc: Location) -> bool:
        """Return True when the point lies inside the map."""
        return 0 <= loc.x <= self.map_size and 0 <= loc.y <= self.map_size

    def intersections(self) -> List[Location]:
        """Return every street intersection on the map."""
        count = self.grid_dimension + 1
        return [
            Location(i * self.cell_size, j * self.cell_size)
            for j in range(count)
            for i in range(count)
        ]

    def road_midpoints(self) -> List[Location]:
        """Return interior points on street segments, excluding intersections.

        Returns:
            List of interior street-segment points.
        """
        size = self.cell_size
        half = size // 2
        n = self.grid_dimension
        points: List[Location] = []
        for i in range(1, n):
            for j in range(n):
                points.append(Location(i * size, j * size + half))
        for j in range(1, n):
            for i in range(n):
                points.append(Location(i * size + half, j * size))
        return points

    def off_street_points(self) -> List[Location]:
        """Return road points inside cells, away from streets and cell centres.

        Each point has neither coordinate at an integer hundred, so it is
        not on a grid line and not on the map boundary. The offset of 25
        keeps the points distinct from restaurant and customer cell centres.

        Returns:
            List of 64 cell-interior road points.
        """
        size = self.cell_size
        offset = size // 4
        n = self.grid_dimension
        return [
            Location(i * size + offset, j * size + offset)
            for j in range(n)
            for i in range(n)
        ]

    def anchor_points(self, loc: Location) -> List[Location]:
        """Return the intersections from which ``loc`` can be reached.

        An intersection anchors itself. A cell centre or cell-interior point
        is anchored by its four corners. A mid-block street point is anchored
        by the two ends of its block.

        Args:
            loc: Any location on the map.

        Returns:
            Sorted list of anchor intersections.
        """

        def bounds(value: int) -> set:
            low = (value // self.cell_size) * self.cell_size
            high = low if value % self.cell_size == 0 else low + self.cell_size
            return {max(0, min(self.map_size, low)), max(0, min(self.map_size, high))}

        xs = sorted(bounds(loc.x))
        ys = sorted(bounds(loc.y))
        return [Location(a, b) for a in xs for b in ys]

    def spawn_point(self, index: int) -> Location:
        """Return a deterministic road point inside a cell for ``index``.

        Args:
            index: Any integer (typically the rider id).

        Returns:
            A road location strictly inside the map, spread across the city.
        """
        points = self.off_street_points()
        return points[(int(index) * 17 + 5) % len(points)]
