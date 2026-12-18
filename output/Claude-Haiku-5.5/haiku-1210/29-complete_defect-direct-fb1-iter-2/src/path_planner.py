"""Grid-based path planning for the 8x8 food delivery map.

The map is 800x800 units split into an 8x8 grid of 100x100 cells. Streets
lie on the grid lines (coordinates that are multiples of 100). Cell centers
(``50 + 100k``) are the pickup and drop-off points.

Routes are computed on a lattice with a 50-unit step, so every waypoint is
either a street point or a cell center. Movement along a street costs less
than off-street movement, which prioritizes streets. Off-street movement is
only allowed from the start point (leaving a cell) or into the goal point
(entering a cell), which handles the special case of approaching a target
directly above or below it. If no lattice route exists (for example when
the start is not lattice-aligned), an L-shaped fallback route is returned.
"""

import heapq
from typing import Dict, Generator, Iterable, List, Tuple

GRID_SIZE = 8
CELL_SIZE = 100
MAP_SIZE = GRID_SIZE * CELL_SIZE
LATTICE_STEP = 50
STREET_COST = 1
OFF_STREET_COST = 2

Point = Tuple[int, int]


def validate_coordinate(value: object) -> int:
    """Validate that a value is an integer coordinate within the map.

    Args:
        value: Candidate coordinate.

    Returns:
        The coordinate as an int.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= MAP_SIZE:
        raise ValueError(
            f"coordinate {value} is outside the range 0-{MAP_SIZE}")
    return value


def to_cell_index(value: int) -> int:
    """Return the raw grid index of a coordinate (``value // 100``).

    Args:
        value: Coordinate in units.

    Returns:
        Cell index along one axis.
    """
    return value // CELL_SIZE


def to_cell_center(value: int) -> int:
    """Convert one coordinate to the center of its grid cell.

    Implements the PRD rule ``center = (value // 100) * 100 + 50``.

    Args:
        value: Coordinate in units.

    Returns:
        Center coordinate of the containing cell.
    """
    return (value // CELL_SIZE) * CELL_SIZE + CELL_SIZE // 2


def to_cell_point(x: int, y: int) -> Point:
    """Convert a raw map coordinate pair to its cell-center point.

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    return (to_cell_center(x), to_cell_center(y))


def is_street_point(point: Point) -> bool:
    """Return True when a point lies on a street grid line.

    Args:
        point: ``(x, y)`` point.
    """
    return point[0] % CELL_SIZE == 0 or point[1] % CELL_SIZE == 0


def is_cell_center(point: Point) -> bool:
    """Return True when a point is the center of a grid cell.

    Args:
        point: ``(x, y)`` point.
    """
    half = CELL_SIZE // 2
    return point[0] % CELL_SIZE == half and point[1] % CELL_SIZE == half


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class PathPlanner:
    """Dijkstra-based planner over the street lattice."""

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Compute a street-first route from ``start`` to ``goal``.

        Args:
            start: Point where the route begins (not included).
            goal: Point where the route ends (included). A goal on the
                boundary may lie just outside 0-800 when the input was 800.

        Returns:
            Ordered list of waypoints ending at ``goal``. Empty when the
            start and goal are the same point. When no lattice route exists,
            an L-shaped route (horizontal then vertical) is returned.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        best: Dict[Point, int] = {start: 0}
        previous: Dict[Point, Point] = {}
        heap: List[Tuple[int, Point]] = [(0, start)]
        while heap:
            cost, node = heapq.heappop(heap)
            if node == goal:
                break
            if cost > best[node]:
                continue
            for nxt, step in self._neighbors(node, start, goal):
                new_cost = cost + step
                if nxt not in best or new_cost < best[nxt]:
                    best[nxt] = new_cost
                    previous[nxt] = node
                    heapq.heappush(heap, (new_cost, nxt))
        if goal not in best:
            return self._fallback(start, goal)
        path: List[Point] = []
        node = goal
        while node != start:
            path.append(node)
            node = previous[node]
        path.reverse()
        return path

    @staticmethod
    def _fallback(start: Point, goal: Point) -> List[Point]:
        """Return an L-shaped route used when no lattice route exists.

        Args:
            start: Route origin.
            goal: Route destination.
        """
        corner = (goal[0], start[1])
        path: List[Point] = []
        if corner != start and corner != goal:
            path.append(corner)
        path.append(goal)
        return path

    @staticmethod
    def path_length(start: Point, waypoints: Iterable[Point]) -> int:
        """Return the total travelled distance along a waypoint list.

        Args:
            start: Starting point.
            waypoints: Ordered waypoints.

        Returns:
            Sum of Manhattan distances between consecutive points.
        """
        total = 0
        current = start
        for point in waypoints:
            total += manhattan(current, point)
            current = point
        return total

    @staticmethod
    def _neighbors(node: Point, start: Point,
                   goal: Point) -> Generator[Tuple[Point, int], None, None]:
        """Yield the traversable neighbors of a lattice node.

        Args:
            node: Current node.
            start: Route origin.
            goal: Route destination.
        """
        x, y = node
        moves = ((LATTICE_STEP, 0), (-LATTICE_STEP, 0),
                 (0, LATTICE_STEP), (0, -LATTICE_STEP))
        for dx, dy in moves:
            nx, ny = x + dx, y + dy
            nxt = (nx, ny)
            in_bounds = 0 <= nx <= MAP_SIZE and 0 <= ny <= MAP_SIZE
            if not in_bounds and nxt != goal:
                continue
            if dy == 0:
                on_street = y % CELL_SIZE == 0
            else:
                on_street = x % CELL_SIZE == 0
            if on_street:
                yield nxt, STREET_COST
            elif node == start or nxt == goal:
                yield nxt, OFF_STREET_COST
