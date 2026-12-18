"""Grid map and path planning utilities.

The 800x800 map is divided into an 8x8 grid of 100x100 cells. Streets run
through the cell centres (coordinates of the form ``100 * k + 50``), so every
legal position lies on a street. Movement is always horizontal first, then
vertical, which keeps riders on streets and yields right-angle turns.
"""

import logging
import math
from typing import Iterable, List, Sequence, Tuple

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIMENSION = 8
CELL_CENTER_OFFSET = CELL_SIZE // 2
MAX_WAIT_TICKS = 3

Point = Tuple[int, int]


class GridCell:
    """A single cell of the 8x8 grid.

    Attributes:
        grid_x: Column index (0-7).
        grid_y: Row index (0-7).
        center_x: X coordinate of the cell centre.
        center_y: Y coordinate of the cell centre.
        symbol: Character used when drawing the cell.
    """

    def __init__(self, grid_x: int, grid_y: int) -> None:
        self.grid_x = grid_x
        self.grid_y = grid_y
        self.center_x = grid_x * CELL_SIZE + CELL_CENTER_OFFSET
        self.center_y = grid_y * CELL_SIZE + CELL_CENTER_OFFSET
        self.symbol = "."


class GridMap:
    """The 8x8 grid representing the 800x800 coordinate system."""

    def __init__(self) -> None:
        self.map_size = MAP_SIZE
        self.cell_size = CELL_SIZE
        self.grid_dimension = GRID_DIMENSION
        self.cells: List[GridCell] = [
            GridCell(gx, gy)
            for gy in range(GRID_DIMENSION)
            for gx in range(GRID_DIMENSION)
        ]

    def get_cell(self, grid_x: int, grid_y: int) -> GridCell:
        """Return the cell at the given column and row index.

        Args:
            grid_x: Column index (0-7).
            grid_y: Row index (0-7).

        Returns:
            The matching GridCell.

        Raises:
            IndexError: If the indices are outside the grid.
        """
        if not (0 <= grid_x < GRID_DIMENSION and 0 <= grid_y < GRID_DIMENSION):
            raise IndexError(f"cell ({grid_x}, {grid_y}) outside the grid")
        return self.cells[grid_y * GRID_DIMENSION + grid_x]

    @staticmethod
    def cell_index(value: int) -> int:
        """Map a coordinate to its cell index, clamped to the grid.

        Args:
            value: Coordinate in map units (0-800).

        Returns:
            Cell index in the range 0-7.
        """
        return min(max(int(value) // CELL_SIZE, 0), GRID_DIMENSION - 1)

    @staticmethod
    def cell_center(value: int) -> int:
        """Convert a coordinate to the centre of its cell.

        Implements ``center = (value // 100) * 100 + 50`` with clamping.

        Args:
            value: Coordinate in map units.

        Returns:
            Centre coordinate of the containing cell.
        """
        return GridMap.cell_index(value) * CELL_SIZE + CELL_CENTER_OFFSET

    @staticmethod
    def is_on_street(x: int, y: int) -> bool:
        """Return True if the point lies on a street line (a cell centre line)."""
        return (x % CELL_SIZE == CELL_CENTER_OFFSET
                or y % CELL_SIZE == CELL_CENTER_OFFSET)


class Route:
    """A planned route made of waypoints.

    Attributes:
        waypoints: Ordered list of (x, y) points, starting at the rider.
        total_distance: Total Manhattan length of the route in map units.
        estimated_time: Estimated number of ticks needed to follow the route.
    """

    def __init__(self, waypoints: List[Point], total_distance: float,
                 estimated_time: int) -> None:
        self.waypoints = list(waypoints)
        self.total_distance = float(total_distance)
        self.estimated_time = int(estimated_time)


class PathPlanner:
    """Grid-based path planner that prefers streets.

    Attributes:
        avoid_conflicts: When True, riders wait for occupied cells.
        grid_map: The GridMap used for the simulation.
    """

    def __init__(self, avoid_conflicts: bool = True,
                 grid_map: GridMap = None) -> None:
        self.avoid_conflicts = avoid_conflicts
        self.grid_map = grid_map or GridMap()

    @staticmethod
    def next_position(x: int, y: int, tx: int, ty: int,
                      speed: int) -> Point:
        """Compute the next position on the way to a target.

        Movement is horizontal first, then vertical. The step never exceeds
        ``speed`` and never overshoots the target coordinate.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            speed: Maximum units to move this tick.

        Returns:
            The new (x, y) position.
        """
        step_limit = max(1, int(speed))
        if x != tx:
            dx = tx - x
            step = min(step_limit, abs(dx))
            return (x + step if dx > 0 else x - step), y
        if y != ty:
            dy = ty - y
            step = min(step_limit, abs(dy))
            return x, (y + step if dy > 0 else y - step)
        return x, y

    @staticmethod
    def is_directly_aligned(x: int, y: int, tx: int, ty: int) -> bool:
        """Return True when the position is directly above/below or beside
        the target on the same street, but not at the target itself.

        This is the "special case" used for straight-line approaches.
        """
        return (x == tx) != (y == ty)

    @staticmethod
    def is_occupied(x: int, y: int, exclude_id: int,
                    riders: Iterable) -> bool:
        """Return True if another rider currently stands at (x, y)."""
        return any(r.rider_id != exclude_id and r.x == x and r.y == y
                   for r in riders)

    def plan_route(self, start: Point, stops: Sequence[Point],
                   speed: int = 100) -> Route:
        """Plan a continuous route through several stops.

        For every stop the route goes horizontally first, then vertically,
        so each leg follows streets and has right-angle turns only.

        Args:
            start: Starting (x, y) position of the rider.
            stops: Ordered destinations, e.g. [restaurant, customer].
            speed: Rider speed used to estimate the travel time.

        Returns:
            A Route with waypoints, total distance and estimated ticks.
        """
        cur = (int(start[0]), int(start[1]))
        waypoints: List[Point] = [cur]
        total = 0
        for stop in stops:
            target = (int(stop[0]), int(stop[1]))
            corner = (target[0], cur[1])
            for point in (corner, target):
                if point != cur:
                    total += abs(point[0] - cur[0]) + abs(point[1] - cur[1])
                    waypoints.append(point)
                    cur = point
        estimated = math.ceil(total / speed) if speed > 0 else 0
        logger.debug("Planned route %s distance=%s", waypoints, total)
        return Route(waypoints, float(total), estimated)
