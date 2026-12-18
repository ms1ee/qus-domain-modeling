"""Grid model, coordinate conversion, and grid-based path planning.

The map is an 8x8 grid of 100x100 unit cells. Even-indexed rows and
columns are streets; cells where both indices are odd are city blocks.
Paths are computed with Dijkstra's algorithm over 4-neighbourhood cell
moves, where entering a street costs less than entering a block, so
routes prefer streets.
"""

import heapq
import itertools
import logging
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Set, Tuple

import config

logger = logging.getLogger(__name__)

Point = Tuple[int, int]

_DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))
STREET_COST = 1
BLOCK_COST = 2
OCCUPIED_PENALTY = 3


@dataclass
class GridCell:
    """A single cell of the 8x8 map.

    Attributes:
        grid_x: Column index (0-7).
        grid_y: Row index (0-7).
        center_x: X coordinate of the cell centre in map units.
        center_y: Y coordinate of the cell centre in map units.
        is_street: True if the cell lies on a street.
    """

    grid_x: int
    grid_y: int
    center_x: int
    center_y: int
    is_street: bool


@dataclass
class Path:
    """A route through grid cells.

    Attributes:
        steps: Ordered list of cells, including the start cell.
        length: Number of moves (``len(steps) - 1``).
    """

    steps: List[GridCell] = field(default_factory=list)
    length: int = 0

    def waypoints(self) -> List[Point]:
        """Return the centre coordinates of every step in order."""
        return [(cell.center_x, cell.center_y) for cell in self.steps]


def is_street_index(grid_x: int, grid_y: int) -> bool:
    """Return True if the grid index lies on a street.

    Even column or even row indices are streets.

    Args:
        grid_x: Column index.
        grid_y: Row index.
    """
    return grid_x % 2 == 0 or grid_y % 2 == 0


def is_valid_coordinate(value: object) -> bool:
    """Return True if ``value`` is an integer within 0..MAP_SIZE.

    Args:
        value: Candidate coordinate.
    """
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and 0 <= value <= config.MAP_SIZE
    )


def cell_index(coord: int) -> int:
    """Convert a map coordinate to a clamped grid index.

    Coordinates equal to MAP_SIZE (800) map to the last cell.

    Args:
        coord: Map coordinate in units.
    """
    index = int(coord) // config.CELL_SIZE
    return max(0, min(config.GRID_SIZE - 1, index))


def cell_center(coord: int) -> int:
    """Return the centre coordinate of the cell containing ``coord``.

    Implements ``center = (grid // 100) * 100 + 50`` with clamping.

    Args:
        coord: Map coordinate in units.
    """
    return cell_index(coord) * config.CELL_SIZE + config.CELL_SIZE // 2


def to_grid_point(x: int, y: int) -> Point:
    """Snap a map coordinate pair to the centre of its grid cell.

    Args:
        x: X coordinate in units.
        y: Y coordinate in units.
    """
    return cell_center(x), cell_center(y)


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Grid:
    """The 8x8 map composed of 64 ``GridCell`` objects."""

    def __init__(
        self,
        width: int = config.GRID_SIZE,
        height: int = config.GRID_SIZE,
        cell_size: int = config.CELL_SIZE,
    ) -> None:
        """Create the grid and precompute every cell.

        Args:
            width: Number of columns.
            height: Number of rows.
            cell_size: Size of one cell in map units.
        """
        self.width = width
        self.height = height
        self.cell_size = cell_size
        self._cells = {}
        for gy in range(height):
            for gx in range(width):
                self._cells[(gx, gy)] = GridCell(
                    grid_x=gx,
                    grid_y=gy,
                    center_x=gx * cell_size + cell_size // 2,
                    center_y=gy * cell_size + cell_size // 2,
                    is_street=is_street_index(gx, gy),
                )

    def in_bounds(self, gx: int, gy: int) -> bool:
        """Return True if the grid index is inside the map."""
        return 0 <= gx < self.width and 0 <= gy < self.height

    def get_cell(self, gx: int, gy: int) -> GridCell:
        """Return the cell at the given grid index.

        Raises:
            IndexError: If the index is outside the grid.
        """
        if not self.in_bounds(gx, gy):
            raise IndexError(f"Grid index out of bounds: ({gx}, {gy})")
        return self._cells[(gx, gy)]

    def cells(self) -> List[GridCell]:
        """Return all cells, row by row."""
        return list(self._cells.values())


class PathPlanner:
    """Grid-based path planner preferring street movement."""

    def __init__(self, grid: Optional[Grid] = None) -> None:
        """Create a planner.

        Args:
            grid: Optional grid instance; a default 8x8 grid is created
                when omitted.
        """
        self.grid = grid or Grid()

    @staticmethod
    def is_street(gx: int, gy: int) -> bool:
        """Return True if the grid index is a street cell."""
        return is_street_index(gx, gy)

    def plan(
        self,
        start: Point,
        goal: Point,
        occupied: Optional[Set[Tuple[int, int]]] = None,
    ) -> Path:
        """Compute a street-preferring path between two map points.

        Args:
            start: Start point in map units.
            goal: Goal point in map units.
            occupied: Optional set of grid indices occupied by other
                riders; these cells are penalised to avoid conflicts.

        Returns:
            A ``Path`` whose steps run from the start cell to the goal
            cell. Consecutive steps differ in exactly one axis by one.
        """
        sx, sy = cell_index(start[0]), cell_index(start[1])
        gx, gy = cell_index(goal[0]), cell_index(goal[1])
        if (sx, sy) == (gx, gy):
            return Path([self.grid.get_cell(sx, sy)], 0)

        best = {(sx, sy): 0}
        prev = {}
        heap = [(0, sx, sy)]
        while heap:
            dist, x, y = heapq.heappop(heap)
            if (x, y) == (gx, gy):
                break
            if dist > best.get((x, y), dist):
                continue
            for dx, dy in _DIRECTIONS:
                nx, ny = x + dx, y + dy
                if not self.grid.in_bounds(nx, ny):
                    continue
                step = STREET_COST if self.is_street(nx, ny) else BLOCK_COST
                if (
                    occupied
                    and (nx, ny) in occupied
                    and (nx, ny) != (gx, gy)
                ):
                    step += OCCUPIED_PENALTY
                new_dist = dist + step
                if new_dist < best.get((nx, ny), float("inf")):
                    best[(nx, ny)] = new_dist
                    prev[(nx, ny)] = (x, y)
                    heapq.heappush(heap, (new_dist, nx, ny))

        if (gx, gy) not in prev:
            raise RuntimeError(f"No path found from {start} to {goal}")

        indices = []
        current = (gx, gy)
        while current != (sx, sy):
            indices.append(current)
            current = prev[current]
        indices.append((sx, sy))
        indices.reverse()
        steps = [self.grid.get_cell(ix, iy) for ix, iy in indices]
        return Path(steps=steps, length=len(steps) - 1)

    def plan_route(self, start: Point, stops: Sequence[Point]) -> Path:
        """Plan a continuous route visiting every stop.

        Tries every visiting order of the stops (intended for small
        numbers of stops) and returns the shortest combined path.

        Args:
            start: Starting point in map units.
            stops: Destinations to visit (e.g. restaurant, customer).

        Returns:
            The shortest combined ``Path``.
        """
        if not stops:
            return Path([self.grid.get_cell(
                cell_index(start[0]), cell_index(start[1]))], 0)
        best_path: Optional[Path] = None
        for order in itertools.permutations(stops):
            combined = self._chain(start, order)
            if best_path is None or combined.length < best_path.length:
                best_path = combined
        return best_path

    def _chain(self, start: Point, stops: Sequence[Point]) -> Path:
        """Chain point-to-point plans through ``stops`` in order."""
        steps: List[GridCell] = []
        current = start
        for stop in stops:
            segment = self.plan(current, stop)
            if steps:
                steps.extend(segment.steps[1:])
            else:
                steps.extend(segment.steps)
            current = stop
        return Path(steps=steps, length=max(0, len(steps) - 1))
