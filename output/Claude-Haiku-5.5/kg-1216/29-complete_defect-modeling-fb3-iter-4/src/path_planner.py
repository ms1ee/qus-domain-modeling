"""Grid model and street-priority path planning.

The city is an 800x800 unit area split into an 8x8 grid of 100x100 cells.
Streets are the grid lines (points whose x or y is a multiple of 100).
Riders travel along streets using axis-aligned segments; the short
"access legs" between a cell centre and the nearest street are the only
segments that leave the streets.
"""

from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import config

Point = Tuple[int, int]


def validate_coordinate(value: object) -> int:
    """Validate that ``value`` is an integer within the map range.

    Args:
        value: Candidate coordinate.

    Returns:
        The coordinate as an ``int``.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= config.MAP_SIZE:
        raise ValueError(
            f"coordinate {value} out of range 0-{config.MAP_SIZE}"
        )
    return value


def grid_center(x: int, y: int) -> Point:
    """Convert a map coordinate to the centre of its grid cell.

    Uses ``center = (coord // 100) * 100 + 50`` with boundary clamping so
    that coordinate 800 maps to the last cell.

    Args:
        x: X coordinate (0-800).
        y: Y coordinate (0-800).

    Returns:
        The ``(center_x, center_y)`` tuple.
    """
    validate_coordinate(x)
    validate_coordinate(y)
    size = config.GRID_CELL_SIZE
    col = min(x // size, config.GRID_SIZE - 1)
    row = min(y // size, config.GRID_SIZE - 1)
    half = size // 2
    return (col * size + half, row * size + half)


def is_street_point(x: int, y: int) -> bool:
    """Return ``True`` if the point lies on a street (grid line)."""
    size = config.GRID_CELL_SIZE
    return x % size == 0 or y % size == 0


@dataclass
class Cell:
    """A single 100x100 block of the grid map."""

    row: int
    col: int
    center_x: int
    center_y: int
    is_street: bool = False


class GridMap:
    """The 8x8 cell grid covering the 800x800 coordinate system."""

    def __init__(
        self,
        size: int = config.MAP_SIZE,
        cell_size: int = config.GRID_CELL_SIZE,
    ) -> None:
        """Create the grid and its cell objects.

        Args:
            size: Map width/height in units.
            cell_size: Width/height of one cell in units.
        """
        self.width = size
        self.height = size
        self.cell_size = cell_size
        self.columns = size // cell_size
        self.rows = size // cell_size
        half = cell_size // 2
        self.cells: List[List[Cell]] = [
            [
                Cell(
                    row=r,
                    col=c,
                    center_x=c * cell_size + half,
                    center_y=r * cell_size + half,
                )
                for c in range(self.columns)
            ]
            for r in range(self.rows)
        ]

    def cell_at(self, x: int, y: int) -> Cell:
        """Return the cell containing the coordinate ``(x, y)``.

        Args:
            x: X coordinate (0-800).
            y: Y coordinate (0-800).

        Returns:
            The matching :class:`Cell`.
        """
        validate_coordinate(x)
        validate_coordinate(y)
        col = min(x // self.cell_size, self.columns - 1)
        row = min(y // self.cell_size, self.rows - 1)
        return self.cells[row][col]

    @staticmethod
    def is_street(x: int, y: int) -> bool:
        """Return ``True`` if ``(x, y)`` lies on a street line."""
        return is_street_point(x, y)


class PathPlanner:
    """Grid-based route planner that prefers street segments."""

    def __init__(self, grid: Optional[GridMap] = None) -> None:
        """Create a planner bound to a grid map.

        Args:
            grid: Map to plan on; a default 8x8 grid is created if omitted.
        """
        self.grid = grid or GridMap()
        self.street_priority = True
        self.map_size = self.grid.width
        self.cell_size = self.grid.cell_size

    def snap(self, value: int) -> int:
        """Snap a single coordinate to the nearest street line.

        Ties (a cell-centre offset of exactly 50) are rounded up. The result
        is clamped to the map bounds.

        Args:
            value: Coordinate to snap.

        Returns:
            The nearest multiple of the cell size within the map.
        """
        cs = self.cell_size
        snapped = ((value + cs // 2) // cs) * cs
        return min(max(snapped, 0), self.map_size)

    def plan(self, start: Point, end: Point) -> List[Point]:
        """Plan an axis-aligned route from ``start`` to ``end``.

        The route leaves ``start`` onto the nearest vertical street, travels
        along the street grid, and enters ``end`` from the nearest vertical
        street. Consecutive waypoints always share an x or y coordinate.

        Args:
            start: Starting point ``(x, y)``.
            end: Destination point ``(x, y)``.

        Returns:
            Ordered waypoints, excluding ``start`` and ending at ``end``.
            An empty list is returned when start equals end.
        """
        if tuple(start) == tuple(end):
            return []

        sx, sy = start
        ex, ey = end
        ssx, ssy = self.snap(sx), self.snap(sy)
        esx = self.snap(ex)

        candidates: List[Point] = [
            (ssx, sy),    # access leg onto vertical street
            (ssx, ssy),   # reach street intersection
            (esx, ssy),   # travel along horizontal street
            (esx, ey),    # travel along vertical street to target height
            (ex, ey),     # access leg into target cell centre
        ]

        waypoints: List[Point] = []
        current: Point = (sx, sy)
        for point in candidates:
            if point == current:
                continue
            if point[0] != current[0] and point[1] != current[1]:
                corner = (point[0], current[1])
                if corner != current:
                    waypoints.append(corner)
                    current = corner
            waypoints.append(point)
            current = point
        return waypoints

    def plan_multi(self, points: Sequence[Point]) -> List[Point]:
        """Plan one continuous route through several destinations.

        Used for the pickup-then-delivery path, e.g.
        ``[rider_position, restaurant, customer]``.

        Args:
            points: Ordered list of points to visit.

        Returns:
            Concatenated waypoints, excluding the first point.
        """
        if len(points) < 2:
            return []
        route: List[Point] = []
        current = tuple(points[0])
        for nxt in points[1:]:
            route.extend(self.plan(current, tuple(nxt)))
            current = tuple(nxt)
        return route

    @staticmethod
    def path_length(start: Point, waypoints: Sequence[Point]) -> int:
        """Return the total Manhattan length of a waypoint chain.

        Args:
            start: Starting point.
            waypoints: Waypoints in travel order.

        Returns:
            Total distance in map units.
        """
        total = 0
        current = tuple(start)
        for point in waypoints:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = tuple(point)
        return total

    @staticmethod
    def is_special_case(start: Point, end: Point) -> bool:
        """Return ``True`` when the rider is directly above or below the target.

        This is the special movement case from the PRD: the rider and the
        target share the same x coordinate (same column), so the route is a
        single vertical run along that street.

        Args:
            start: Rider position ``(x, y)``.
            end: Target position ``(x, y)``.

        Returns:
            ``True`` if ``start`` and ``end`` have the same x coordinate.
        """
        return start[0] == end[0]
