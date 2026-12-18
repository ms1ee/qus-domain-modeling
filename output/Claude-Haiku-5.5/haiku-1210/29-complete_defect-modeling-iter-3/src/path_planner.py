"""Grid-based path planning for the food delivery simulator.

The city is an 8x8 grid of 100x100 unit cells covering an 800x800 map.
Riders travel between cell centres (``center = index * 100 + 50``).
Cells whose row index or column index is even form streets. Moving
through street cells is cheaper than cutting through blocks, so routes
prefer streets. Riders that share a row or column with their target are
handled as the special "directly above / below" case and move in a
straight line.
"""

import heapq
import logging
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

logger = logging.getLogger(__name__)

GRID_SIZE = 8
CELL_SIZE = 100
MAP_SIZE = GRID_SIZE * CELL_SIZE
STREET_COST = 1
BLOCK_COST = 2
OCCUPIED_COST = 5

Point = Tuple[int, int]
CellIndex = Tuple[int, int]


def to_grid_index(value: int) -> int:
    """Convert a map coordinate (0-800) to a grid index (0-7).

    Values outside the map are clamped to the nearest valid cell.

    Args:
        value: Map coordinate along one axis.

    Returns:
        Grid index along the same axis.
    """
    index = int(value) // CELL_SIZE
    return max(0, min(GRID_SIZE - 1, index))


def cell_center(value: int) -> int:
    """Return the centre coordinate of the cell containing ``value``.

    Implements ``center = (grid // 100) * 100 + 50`` with clamping.

    Args:
        value: Map coordinate along one axis.

    Returns:
        Centre coordinate of the containing cell.
    """
    return to_grid_index(value) * CELL_SIZE + CELL_SIZE // 2


def cell_center_point(grid_x: int, grid_y: int) -> Point:
    """Return the map coordinates of the centre of cell ``(grid_x, grid_y)``.

    Args:
        grid_x: Column index of the cell.
        grid_y: Row index of the cell.

    Returns:
        ``(x, y)`` centre point.
    """
    return (grid_x * CELL_SIZE + CELL_SIZE // 2, grid_y * CELL_SIZE + CELL_SIZE // 2)


@dataclass(frozen=True)
class Cell:
    """A single grid cell of the city map.

    Attributes:
        grid_x: Column index (0-7).
        grid_y: Row index (0-7).
        is_street: True when the cell lies on a street row or column.
        center_x: X coordinate of the cell centre.
        center_y: Y coordinate of the cell centre.
    """

    grid_x: int
    grid_y: int
    is_street: bool
    center_x: int
    center_y: int


class Grid:
    """The 8x8 city grid composed of 64 cells."""

    def __init__(self, size: int = GRID_SIZE) -> None:
        """Build all cells of the grid.

        Args:
            size: Number of cells per side.
        """
        self.width = size
        self.height = size
        self.map_size = size * CELL_SIZE
        self._cells: Dict[CellIndex, Cell] = {}
        for grid_y in range(size):
            for grid_x in range(size):
                center_x, center_y = cell_center_point(grid_x, grid_y)
                is_street = grid_x % 2 == 0 or grid_y % 2 == 0
                self._cells[(grid_x, grid_y)] = Cell(
                    grid_x, grid_y, is_street, center_x, center_y
                )

    def get_cell(self, grid_x: int, grid_y: int) -> Cell:
        """Return the cell at the given grid index.

        Args:
            grid_x: Column index.
            grid_y: Row index.

        Returns:
            The matching :class:`Cell`.
        """
        return self._cells[(grid_x, grid_y)]

    def cells(self) -> List[Cell]:
        """Return all cells of the grid."""
        return list(self._cells.values())

    def contains(self, grid_x: int, grid_y: int) -> bool:
        """Return True when the grid index lies inside the grid."""
        return 0 <= grid_x < self.width and 0 <= grid_y < self.height


class PathPlanner:
    """Computes street-preferring, right-angle routes between map points."""

    def __init__(self, grid: Optional[Grid] = None) -> None:
        """Create a planner.

        Args:
            grid: Optional grid instance; a default 8x8 grid is built if omitted.
        """
        self.grid = grid or Grid()
        self.grid_size = self.grid.width
        self.cell_size = CELL_SIZE

    def plan(
        self,
        start: Point,
        goal: Point,
        occupied: Optional[Iterable[CellIndex]] = None,
    ) -> List[Point]:
        """Plan a route from ``start`` to ``goal``.

        The returned list contains the cell-centre waypoints visited after
        the start, ending with the goal's cell centre. An empty list means
        the rider is already at the goal cell.

        Args:
            start: Starting map coordinate.
            goal: Target map coordinate.
            occupied: Grid cells currently occupied by other riders; these
                are penalised so that routes avoid them when possible.

        Returns:
            Ordered list of waypoint coordinates.
        """
        start_cell = (to_grid_index(start[0]), to_grid_index(start[1]))
        goal_cell = (to_grid_index(goal[0]), to_grid_index(goal[1]))
        if start_cell == goal_cell:
            return []
        blocked: Set[CellIndex] = set(occupied or ())
        if start_cell[0] == goal_cell[0] or start_cell[1] == goal_cell[1]:
            # Special case: target directly above/below or left/right.
            cells = self._straight_line(start_cell, goal_cell)
        else:
            cells = self._dijkstra(start_cell, goal_cell, blocked)
        return [cell_center_point(gx, gy) for gx, gy in cells]

    def plan_order_route(
        self,
        start: Point,
        restaurant: Point,
        customer: Point,
        occupied: Optional[Iterable[CellIndex]] = None,
    ) -> List[Point]:
        """Plan the continuous route start -> restaurant -> customer.

        Args:
            start: Rider position.
            restaurant: Pickup coordinate.
            customer: Delivery coordinate.
            occupied: Occupied grid cells to avoid when possible.

        Returns:
            Waypoints visited after ``start``.
        """
        occupied_set = set(occupied or ())
        first_leg = self.plan(start, restaurant, occupied_set)
        second_start = restaurant
        if first_leg:
            second_start = first_leg[-1]
        second_leg = self.plan(second_start, customer, occupied_set)
        return first_leg + second_leg

    @staticmethod
    def path_length(start: Point, waypoints: Sequence[Point]) -> float:
        """Return the Manhattan length of a route through ``waypoints``.

        Args:
            start: Starting coordinate.
            waypoints: Ordered waypoints.

        Returns:
            Total travel distance in map units.
        """
        total = 0.0
        current = start
        for point in waypoints:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = point
        return total

    @staticmethod
    def _straight_line(
        start: CellIndex, goal: CellIndex
    ) -> List[CellIndex]:
        """Return the cells of a straight line from start to goal (exclusive of start)."""
        start_x, start_y = start
        goal_x, goal_y = goal
        cells: List[CellIndex] = []
        if start_x == goal_x:
            step = 1 if goal_y > start_y else -1
            for grid_y in range(start_y + step, goal_y + step, step):
                cells.append((start_x, grid_y))
        else:
            step = 1 if goal_x > start_x else -1
            for grid_x in range(start_x + step, goal_x + step, step):
                cells.append((grid_x, start_y))
        return cells

    def _dijkstra(
        self, start: CellIndex, goal: CellIndex, blocked: Set[CellIndex]
    ) -> List[CellIndex]:
        """Find the cheapest street-preferring cell path using Dijkstra's algorithm."""
        infinity = float("inf")
        dist: Dict[CellIndex, float] = {start: 0.0}
        prev: Dict[CellIndex, CellIndex] = {}
        heap: List[Tuple[float, CellIndex]] = [(0.0, start)]
        while heap:
            cost_so_far, node = heapq.heappop(heap)
            if node == goal:
                break
            if cost_so_far > dist.get(node, infinity):
                continue
            node_x, node_y = node
            for d_x, d_y in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                next_x, next_y = node_x + d_x, node_y + d_y
                if not self.grid.contains(next_x, next_y):
                    continue
                nxt = (next_x, next_y)
                cell = self.grid.get_cell(next_x, next_y)
                step_cost = STREET_COST if cell.is_street else BLOCK_COST
                if nxt in blocked and nxt != goal:
                    step_cost += OCCUPIED_COST
                new_cost = cost_so_far + step_cost
                if new_cost < dist.get(nxt, infinity):
                    dist[nxt] = new_cost
                    prev[nxt] = node
                    heapq.heappush(heap, (new_cost, nxt))
        if goal not in dist:
            logger.warning("No path found from %s to %s", start, goal)
            return []
        path: List[CellIndex] = []
        node = goal
        while node != start:
            path.append(node)
            node = prev[node]
        path.reverse()
        return path
