"""Grid-based path planning for the food delivery dispatch simulator.

Map model
---------
The city is an 800x800 unit square divided into an 8x8 grid of 100x100
cells. Streets run along every line where ``x % 100 == 0`` or
``y % 100 == 0``. Order locations (restaurants and customers) are mapped to
cell centres, i.e. points where both coordinates satisfy ``% 100 == 50``.

Movement is planned on a lattice with 50-unit spacing. Street lattice points
form the road network. A cell centre is a dead-end location: a route may start
at it or end at it, but never pass through it. This guarantees that riders
never cut through the middle of a block and that all movement follows streets
(except the short entry/exit leg inside the start or goal block).
"""

import logging
from collections import deque
from dataclasses import dataclass
from typing import Deque, Dict, List, Optional, Tuple

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = MAP_SIZE // CELL_SIZE
LATTICE_STEP = 50
HALF_CELL = CELL_SIZE // 2

Point = Tuple[int, int]

logger = logging.getLogger("dispatch.path_planner")


def clamp_coordinate(value: int) -> int:
    """Clamp a coordinate into the valid map range ``[0, MAP_SIZE - 1]``.

    Args:
        value: Raw coordinate value.

    Returns:
        The clamped integer coordinate.
    """
    return max(0, min(MAP_SIZE - 1, int(value)))


def to_cell_center(x: int, y: int) -> Point:
    """Convert an input coordinate into the centre of its grid cell.

    Uses ``center = (grid // 100) * 100 + 50`` for each axis. Input values
    equal to 800 are treated as the last cell (clamped to 799).

    Args:
        x: Input x coordinate (0-800).
        y: Input y coordinate (0-800).

    Returns:
        ``(center_x, center_y)`` tuple of integers.
    """
    cx = (clamp_coordinate(x) // CELL_SIZE) * CELL_SIZE + HALF_CELL
    cy = (clamp_coordinate(y) // CELL_SIZE) * CELL_SIZE + HALF_CELL
    return cx, cy


def is_street_point(x: int, y: int) -> bool:
    """Return True if the point lies on a street (grid line).

    Args:
        x: x coordinate.
        y: y coordinate.
    """
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def is_cell_center(x: int, y: int) -> bool:
    """Return True if the point is a cell centre (restaurant/customer spot).

    Args:
        x: x coordinate.
        y: y coordinate.
    """
    return x % CELL_SIZE == HALF_CELL and y % CELL_SIZE == HALF_CELL


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point ``(x, y)``.
        b: Second point ``(x, y)``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


@dataclass(frozen=True)
class Cell:
    """A single cell of the 8x8 grid.

    Attributes:
        grid_x: Column index (0-7).
        grid_y: Row index (0-7).
        type: Cell type, ``"location"`` for the cell centre point.
    """

    grid_x: int
    grid_y: int
    type: str = "location"


class Grid:
    """Representation of the 8x8 grid map.

    Attributes:
        map_size: Side length of the map in units.
        cell_size: Side length of one grid cell in units.
        width: Number of columns.
        height: Number of rows.
    """

    def __init__(self, map_size: int = MAP_SIZE, cell_size: int = CELL_SIZE) -> None:
        """Create a grid.

        Args:
            map_size: Side length of the square map.
            cell_size: Side length of each cell.
        """
        self.map_size = map_size
        self.cell_size = cell_size
        self.width = map_size // cell_size
        self.height = map_size // cell_size

    def contains(self, x: int, y: int) -> bool:
        """Return True if ``(x, y)`` lies inside the map.

        Args:
            x: x coordinate.
            y: y coordinate.
        """
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def cell_index(self, x: int, y: int) -> Tuple[int, int]:
        """Return the ``(grid_x, grid_y)`` cell index containing a point.

        Args:
            x: x coordinate.
            y: y coordinate.
        """
        gx = min(max(int(x), 0), self.map_size - 1) // self.cell_size
        gy = min(max(int(y), 0), self.map_size - 1) // self.cell_size
        return gx, gy

    def cell_center(self, grid_x: int, grid_y: int) -> Point:
        """Return the centre point of a cell.

        Args:
            grid_x: Column index.
            grid_y: Row index.
        """
        return (grid_x * self.cell_size + self.cell_size // 2,
                grid_y * self.cell_size + self.cell_size // 2)

    def cells(self) -> List[Cell]:
        """Return all 64 cells of the grid as :class:`Cell` objects."""
        return [Cell(gx, gy) for gy in range(self.height) for gx in range(self.width)]


class PathPlanner:
    """Shortest-path planner that follows the street network.

    The planner performs a breadth-first search on the 50-unit lattice. Only
    street points may be traversed, so every leg of a route is a straight
    segment along a street, with right-angle turns at intersections. Start and
    goal locations (cell centres) are allowed as route endpoints.

    Attributes:
        grid: The map used for planning.
        prefer_streets: Always True; routes never leave the street network
            except for the entry/exit leg of the start or goal cell.
    """

    def __init__(self, grid: Optional[Grid] = None) -> None:
        """Create a planner.

        Args:
            grid: Optional grid; a default 800x800 / 100-unit grid is used if omitted.
        """
        self.grid = grid if grid is not None else Grid()
        self.prefer_streets = True

    @staticmethod
    def snap_to_lattice(point: Point) -> Point:
        """Snap a point to the nearest 50-unit lattice point inside the map.

        Args:
            point: Point to snap.

        Returns:
            The snapped lattice point.
        """
        x, y = int(point[0]), int(point[1])
        sx = ((x + LATTICE_STEP // 2) // LATTICE_STEP) * LATTICE_STEP
        sy = ((y + LATTICE_STEP // 2) // LATTICE_STEP) * LATTICE_STEP
        return min(MAP_SIZE, max(0, sx)), min(MAP_SIZE, max(0, sy))

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Compute a street-following route from ``start`` to ``goal``.

        Args:
            start: Current position of the rider.
            goal: Target point (restaurant or customer cell centre).

        Returns:
            Ordered list of waypoints, excluding the start point but including
            the goal. Returns an empty list if the rider is already at the goal.
        """
        s = self.snap_to_lattice(start)
        g = self.snap_to_lattice(goal)
        prefix: List[Point] = [s] if s != (int(start[0]), int(start[1])) else []
        if s == g:
            return prefix
        path = self._search(s, g)
        if path is None:
            logger.warning("No street route from %s to %s; using fallback.", s, g)
            path = self._fallback(s, g)
        return prefix + path

    def route_distance(self, start: Point, goal: Point) -> int:
        """Return the total travelled distance of the planned route.

        Args:
            start: Start point.
            goal: Goal point.

        Returns:
            Sum of Manhattan lengths of all route legs.
        """
        total = 0
        current = (int(start[0]), int(start[1]))
        for point in self.plan(start, goal):
            total += manhattan(current, point)
            current = point
        return total

    def _search(self, start: Point, goal: Point) -> Optional[List[Point]]:
        """Breadth-first search over the street lattice.

        Args:
            start: Lattice start point.
            goal: Lattice goal point.

        Returns:
            Waypoints excluding ``start`` and including ``goal``, or None.
        """
        previous: Dict[Point, Optional[Point]] = {start: None}
        queue: Deque[Point] = deque([start])
        while queue:
            current = queue.popleft()
            if current == goal:
                break
            for nxt in self._neighbors(current):
                if nxt in previous:
                    continue
                if not self._can_step(current, nxt, start, goal):
                    continue
                previous[nxt] = current
                queue.append(nxt)
        if goal not in previous:
            return None
        path: List[Point] = []
        node: Optional[Point] = goal
        while node is not None and node != start:
            path.append(node)
            node = previous[node]
        path.reverse()
        return path

    @staticmethod
    def _can_step(a: Point, b: Point, start: Point, goal: Point) -> bool:
        """Decide whether the planner may step from ``a`` to ``b``.

        Args:
            a: Current lattice point.
            b: Candidate next lattice point.
            start: Route start point.
            goal: Route goal point.
        """
        if b != goal and not is_street_point(*b):
            return False
        if is_street_point(*a) and is_street_point(*b):
            return True
        if a == start and not is_street_point(*a):
            return True
        if b == goal and not is_street_point(*b):
            return True
        return False

    @staticmethod
    def _neighbors(point: Point) -> List[Point]:
        """Return the four lattice neighbours of a point inside the map.

        Args:
            point: Lattice point.
        """
        x, y = point
        result = []
        for dx, dy in ((LATTICE_STEP, 0), (-LATTICE_STEP, 0),
                       (0, LATTICE_STEP), (0, -LATTICE_STEP)):
            nx, ny = x + dx, y + dy
            if 0 <= nx <= MAP_SIZE and 0 <= ny <= MAP_SIZE:
                result.append((nx, ny))
        return result

    @staticmethod
    def _fallback(start: Point, goal: Point) -> List[Point]:
        """Return a simple right-angle path used when no street route exists.

        Args:
            start: Lattice start point.
            goal: Lattice goal point.
        """
        corner = (goal[0], start[1])
        points: List[Point] = []
        if corner != start and corner != goal:
            points.append(corner)
        points.append(goal)
        return points
