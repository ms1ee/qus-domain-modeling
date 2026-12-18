"""Grid-based path planning for the 800x800 dispatch map.

The map is an 8x8 grid of 100x100 unit cells. Cell centers lie at
``cell * 100 + 50``. Street lines run through the cell centers, so every
point whose x or y coordinate is a cell-center line lies on a street.
Routes move only along streets, using right-angle turns.
"""

import logging
from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence, Set, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
CELL_CENTER_OFFSET = CELL_SIZE // 2

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class GridCell:
    """A single cell of the 8x8 grid.

    Attributes:
        grid_x: Column index (0-7).
        grid_y: Row index (0-7).
        center_x: X coordinate of the cell center.
        center_y: Y coordinate of the cell center.
        is_street: True when the cell center lies on the street network.
    """

    grid_x: int
    grid_y: int
    center_x: int
    center_y: int
    is_street: bool = True


def validate_coordinate(value: object, name: str = "coordinate") -> int:
    """Validate that ``value`` is an integer within the map range.

    Args:
        value: Candidate coordinate.
        name: Name used in error messages.

    Returns:
        The validated integer coordinate.

    Raises:
        ValueError: If the value is not an integer or is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(f"{name} {value} is out of range 0-{MAP_SIZE}")
    return value


def clamp_coordinate(value: int) -> int:
    """Clamp an integer coordinate into the map range 0-800.

    Args:
        value: Coordinate to clamp.

    Returns:
        The clamped coordinate.

    Raises:
        TypeError: If ``value`` is not an integer.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate must be an integer, got {value!r}")
    return max(0, min(MAP_SIZE, value))


def grid_index(value: int) -> int:
    """Return the grid index (0-7) containing a coordinate.

    Coordinate 800 (the map edge) is mapped into the last cell (index 7).

    Args:
        value: Map coordinate.

    Returns:
        Grid index along that axis.
    """
    return min(clamp_coordinate(value) // CELL_SIZE, GRID_SIZE - 1)


def cell_center(value: int) -> int:
    """Convert a map coordinate to the center of its grid cell.

    Implements ``center = (value // 100) * 100 + 50`` with edge clamping.

    Args:
        value: Map coordinate (0-800).

    Returns:
        Center coordinate of the containing cell.
    """
    return grid_index(value) * CELL_SIZE + CELL_CENTER_OFFSET


def to_cell_center(point: Point) -> Point:
    """Snap an ``(x, y)`` point to the center of its grid cell.

    Args:
        point: Map coordinates.

    Returns:
        Cell-center coordinates.
    """
    return cell_center(point[0]), cell_center(point[1])


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.

    Returns:
        ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def path_length(start: Point, waypoints: Iterable[Point]) -> int:
    """Return the total Manhattan length of a waypoint chain.

    Args:
        start: Starting point.
        waypoints: Ordered waypoints after the start.

    Returns:
        Sum of segment lengths.
    """
    total = 0
    current = start
    for point in waypoints:
        total += manhattan(current, point)
        current = point
    return total


class PathPlanner:
    """Computes street-following routes on the grid.

    Special cases handled:
        * Target directly above or below (or left/right): a straight
          movement along the street is returned.
        * Otherwise an L-shaped route with one right-angle turn is returned.
        * Corner conflicts: when a corner is occupied by another rider
          (passed as ``avoid``) the alternative corner is used, which
          reduces path conflicts and deadlocks.
    """

    def __init__(self, grid_size: int = GRID_SIZE, cell_size: int = CELL_SIZE) -> None:
        """Create a planner and build the grid cell table.

        Args:
            grid_size: Number of cells per side (default 8).
            cell_size: Size of one cell in map units (default 100).
        """
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.cells: List[GridCell] = self._build_cells()

    def _build_cells(self) -> List[GridCell]:
        """Create the list of 64 grid cells with their centers.

        Returns:
            List of GridCell objects ordered row by row.
        """
        cells: List[GridCell] = []
        for gy in range(self.grid_size):
            for gx in range(self.grid_size):
                cells.append(
                    GridCell(
                        grid_x=gx,
                        grid_y=gy,
                        center_x=gx * self.cell_size + self.cell_size // 2,
                        center_y=gy * self.cell_size + self.cell_size // 2,
                        is_street=True,
                    )
                )
        return cells

    def cell_at(self, point: Point) -> GridCell:
        """Return the GridCell containing ``point``.

        Args:
            point: Map coordinates.

        Returns:
            The GridCell that contains the point.
        """
        gx = grid_index(point[0])
        gy = grid_index(point[1])
        return self.cells[gy * self.grid_size + gx]

    @staticmethod
    def is_on_street(point: Point) -> bool:
        """Return True if the point lies on a street line.

        Args:
            point: Map coordinates.

        Returns:
            True when x or y is aligned with a cell-center street line.
        """
        half = CELL_CENTER_OFFSET
        return point[0] % CELL_SIZE == half or point[1] % CELL_SIZE == half

    def plan(
        self,
        start: Point,
        goal: Point,
        avoid: Optional[Set[Point]] = None,
    ) -> List[Point]:
        """Plan a street route from ``start`` to ``goal``.

        Args:
            start: Current position.
            goal: Destination position.
            avoid: Points (usually other riders' positions) to avoid as
                corner points when an alternative exists.

        Returns:
            Ordered list of waypoints ending with ``goal``. The list is
            empty when start equals goal.
        """
        if start == goal:
            return []
        if start[0] == goal[0] or start[1] == goal[1]:
            # Directly above/below or left/right: straight street movement.
            return [goal]
        avoid = avoid or set()
        horizontal_first = (goal[0], start[1])
        vertical_first = (start[0], goal[1])
        corner = horizontal_first
        if horizontal_first in avoid and vertical_first not in avoid:
            corner = vertical_first
            logger.debug("Route %s->%s: using alternate corner %s", start, goal, corner)
        return [corner, goal]

    def plan_route(
        self,
        start: Point,
        stops: Sequence[Point],
        avoid: Optional[Set[Point]] = None,
    ) -> List[Point]:
        """Plan a continuous route visiting several stops in order.

        This implements multi-destination planning for the restaurant to
        customer path: each leg starts where the previous one ended.

        Args:
            start: Starting position.
            stops: Ordered stops to visit.
            avoid: Points to avoid as corner points.

        Returns:
            Concatenated waypoint list (start not included).
        """
        route: List[Point] = []
        current = start
        for stop in stops:
            route.extend(self.plan(current, stop, avoid))
            current = stop
        return route
