"""Grid-based path planning for the 8x8 food delivery map.

The map is an 800x800 coordinate system divided into an 8x8 grid of 100x100
cells. Cell centers are located at ``(grid_x // 100) * 100 + 50``. Cells whose
row or column index is even form the street network and are cheaper to cross
than building blocks, so routes prefer streets.
"""

import heapq
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Set, Tuple

DEFAULT_GRID_SIZE = 8
DEFAULT_CELL_SIZE = 100
STREET_COST = 1
BUILDING_COST = 3
OCCUPIED_PENALTY = 4

Point = Tuple[int, int]
CellKey = Tuple[int, int]


def clamp(value: int, low: int, high: int) -> int:
    """Clamp ``value`` into the inclusive range ``[low, high]``."""
    return max(low, min(high, value))


def is_street_cell(grid_x: int, grid_y: int) -> bool:
    """Return True when the cell lies on the street network.

    Rows and columns with an even index are streets; cells whose row and
    column are both odd are building blocks.
    """
    return grid_x % 2 == 0 or grid_y % 2 == 0


def snap_to_cell_center(
    x: int,
    y: int,
    grid_size: int = DEFAULT_GRID_SIZE,
    cell_size: int = DEFAULT_CELL_SIZE,
) -> Point:
    """Convert a map coordinate into the center of its grid cell.

    Implements ``center_x = (grid_x // cell_size) * cell_size + cell_size/2``.
    Coordinates equal to the map edge (800) are placed in the last cell.

    Args:
        x: Map x coordinate (0-800).
        y: Map y coordinate (0-800).
        grid_size: Number of cells per axis.
        cell_size: Width/height of one cell in map units.

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    gx = clamp(int(x) // cell_size, 0, grid_size - 1)
    gy = clamp(int(y) // cell_size, 0, grid_size - 1)
    half = cell_size // 2
    return gx * cell_size + half, gy * cell_size + half


@dataclass(frozen=True)
class GridCell:
    """A single cell of the dispatch grid."""

    grid_x: int
    grid_y: int
    center_x: int
    center_y: int
    is_street: bool


@dataclass
class Route:
    """A planned path expressed as ordered grid cells.

    Attributes:
        waypoints: Ordered list of GridCell objects, start first.
        total_distance: Length of the path in map units.
    """

    waypoints: List[GridCell] = field(default_factory=list)
    total_distance: int = 0


class Grid:
    """The 8x8 map composed of 64 GridCell objects."""

    def __init__(
        self,
        width: int = DEFAULT_GRID_SIZE,
        height: int = DEFAULT_GRID_SIZE,
        cell_size: int = DEFAULT_CELL_SIZE,
    ) -> None:
        """Build all cells of the grid.

        Args:
            width: Number of columns.
            height: Number of rows.
            cell_size: Cell width and height in map units.
        """
        self.width = width
        self.height = height
        self.cell_size = cell_size
        self.map_size = width * cell_size
        self._cells: Dict[CellKey, GridCell] = {}
        half = cell_size // 2
        for gy in range(height):
            for gx in range(width):
                self._cells[(gx, gy)] = GridCell(
                    grid_x=gx,
                    grid_y=gy,
                    center_x=gx * cell_size + half,
                    center_y=gy * cell_size + half,
                    is_street=is_street_cell(gx, gy),
                )

    def get(self, grid_x: int, grid_y: int) -> GridCell:
        """Return the cell at the given grid indices."""
        return self._cells[(grid_x, grid_y)]

    def cell_at(self, x: int, y: int) -> GridCell:
        """Return the cell containing map coordinate ``(x, y)``.

        Out-of-range coordinates are clamped to the nearest border cell.
        """
        gx = clamp(int(x) // self.cell_size, 0, self.width - 1)
        gy = clamp(int(y) // self.cell_size, 0, self.height - 1)
        return self._cells[(gx, gy)]

    def cells(self) -> Iterable[GridCell]:
        """Iterate over all cells in row-major order (y, then x)."""
        for gy in range(self.height):
            for gx in range(self.width):
                yield self._cells[(gx, gy)]


class PathPlanner:
    """Grid pathfinding that prioritises streets.

    The planner runs Dijkstra's algorithm over the 4-connected grid. Entering
    a street cell costs ``STREET_COST`` while entering a building cell costs
    ``BUILDING_COST``, so right-angle street routes are preferred. Cells that
    are occupied by other riders receive an extra penalty, which steers new
    routes around existing traffic and reduces head-on path conflicts.
    """

    def __init__(
        self,
        grid_size: int = DEFAULT_GRID_SIZE,
        cell_size: int = DEFAULT_CELL_SIZE,
    ) -> None:
        """Create a planner for a square grid.

        Args:
            grid_size: Number of cells per axis.
            cell_size: Cell size in map units.
        """
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.grid = Grid(grid_size, grid_size, cell_size)

    def plan(
        self,
        start: Point,
        goal: Point,
        occupied: Optional[Iterable[CellKey]] = None,
    ) -> Route:
        """Compute the cheapest street-preferring route between two points.

        Args:
            start: Map coordinate of the start position.
            goal: Map coordinate of the destination.
            occupied: Optional grid cells occupied by other riders.

        Returns:
            A Route whose waypoints begin with the start cell and end with
            the goal cell.

        Raises:
            RuntimeError: If no path can be found (should not happen on a
                connected grid).
        """
        start_cell = self.grid.cell_at(*start)
        goal_cell = self.grid.cell_at(*goal)
        s_key = (start_cell.grid_x, start_cell.grid_y)
        g_key = (goal_cell.grid_x, goal_cell.grid_y)
        blocked: Set[CellKey] = {
            cell for cell in (occupied or ()) if cell not in (s_key, g_key)
        }

        best = {s_key: 0}
        prev: Dict[CellKey, CellKey] = {}
        heap = [(0, s_key)]
        while heap:
            cost_so_far, current = heapq.heappop(heap)
            if current == g_key:
                break
            if cost_so_far > best.get(current, float("inf")):
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nxt = (current[0] + dx, current[1] + dy)
                if not (0 <= nxt[0] < self.grid.width
                        and 0 <= nxt[1] < self.grid.height):
                    continue
                cell = self.grid.get(*nxt)
                step = STREET_COST if cell.is_street else BUILDING_COST
                if nxt in blocked:
                    step += OCCUPIED_PENALTY
                new_cost = cost_so_far + step
                if new_cost < best.get(nxt, float("inf")):
                    best[nxt] = new_cost
                    prev[nxt] = current
                    heapq.heappush(heap, (new_cost, nxt))

        if g_key not in best:
            raise RuntimeError(f"No path from {start} to {goal}")

        path = [g_key]
        while path[-1] != s_key:
            path.append(prev[path[-1]])
        path.reverse()
        waypoints = [self.grid.get(*key) for key in path]
        return Route(waypoints=waypoints,
                     total_distance=(len(path) - 1) * self.cell_size)

    def route_points(
        self,
        start: Point,
        goal: Point,
        occupied: Optional[Iterable[CellKey]] = None,
    ) -> List[Point]:
        """Return the cell-center coordinates to visit after ``start``.

        Args:
            start: Current map coordinate.
            goal: Destination map coordinate.
            occupied: Optional grid cells occupied by other riders.

        Returns:
            List of ``(x, y)`` centers, excluding the start cell.
        """
        route = self.plan(start, goal, occupied)
        return [(c.center_x, c.center_y) for c in route.waypoints[1:]]
