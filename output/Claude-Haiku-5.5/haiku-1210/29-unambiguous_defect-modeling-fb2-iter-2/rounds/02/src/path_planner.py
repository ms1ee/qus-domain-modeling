"""Grid-based path planning for the 8x8 delivery street map.

Coordinate model
----------------
* The map is 800x800 units, split into an 8x8 grid of 100x100 cells.
* Grid lines at multiples of 100 are streets: a point lies on a street when
  its x or y coordinate is a multiple of 100.
* Cell centres (x % 100 == 50 and y % 100 == 50) are restaurant and customer
  locations. They are reached from an adjacent street point.
* Planning runs on a half-cell lattice (step 50), so cell centres are lattice
  nodes as well. Every lattice neighbour of a cell centre is a street point.
"""

from collections import deque
from dataclasses import dataclass
from typing import Dict, Iterable, Iterator, List, Optional, Sequence, Set, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE
LATTICE_STEP = CELL_SIZE // 2


def clamp_coordinate(value: int) -> int:
    """Clamp a coordinate into the map range ``[0, MAP_SIZE]``.

    Args:
        value: Raw integer coordinate.

    Returns:
        The clamped coordinate.
    """
    return max(0, min(MAP_SIZE, int(value)))


def cell_center(value: int) -> int:
    """Convert one coordinate to the centre of its grid cell.

    Implements ``center = (value // 100) * 100 + 50`` with the upper boundary
    (800) mapped to the last cell.

    Args:
        value: Raw coordinate in ``[0, 800]``.

    Returns:
        Centre coordinate of the containing cell.
    """
    index = min(clamp_coordinate(value) // CELL_SIZE, GRID_CELLS - 1)
    return index * CELL_SIZE + CELL_SIZE // 2


def snap_to_cell_center(point: Sequence[int]) -> Point:
    """Snap an ``(x, y)`` point to the centre of its grid cell.

    Args:
        point: Sequence of two integer coordinates.

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    return (cell_center(point[0]), cell_center(point[1]))


def snap_to_lattice(point: Sequence[int]) -> Point:
    """Snap an ``(x, y)`` point to the nearest planning lattice node.

    Args:
        point: Sequence of two integer coordinates.

    Returns:
        Nearest lattice point with coordinates that are multiples of 50.
    """

    def _snap(value: int) -> int:
        """Round one coordinate to the nearest lattice step."""
        stepped = ((int(value) + LATTICE_STEP // 2) // LATTICE_STEP) * LATTICE_STEP
        return clamp_coordinate(stepped)

    return (_snap(point[0]), _snap(point[1]))


def is_street(point: Sequence[int]) -> bool:
    """Return True when the point lies on a street (grid line).

    Args:
        point: Sequence of two integer coordinates.
    """
    return point[0] % CELL_SIZE == 0 or point[1] % CELL_SIZE == 0


def is_intersection(point: Sequence[int]) -> bool:
    """Return True when the point is a street intersection.

    Args:
        point: Sequence of two integer coordinates.
    """
    return point[0] % CELL_SIZE == 0 and point[1] % CELL_SIZE == 0


def is_cell_center(point: Sequence[int]) -> bool:
    """Return True when the point is a grid cell centre.

    Args:
        point: Sequence of two integer coordinates.
    """
    return point[0] % CELL_SIZE == CELL_SIZE // 2 and point[1] % CELL_SIZE == CELL_SIZE // 2


def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point.
        b: Second point.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


@dataclass
class GridCell:
    """A single 100x100 cell of the map.

    Attributes:
        grid_x: Column index (0-7).
        grid_y: Row index (0-7).
        is_street: Whether the cell boundary is a street.
        symbol: Display symbol for the cell.
    """

    grid_x: int
    grid_y: int
    is_street: bool
    symbol: str


class GridMap:
    """Description of the 800x800 map split into 8x8 cells."""

    def __init__(self, width: int = MAP_SIZE, height: int = MAP_SIZE,
                 cell_size: int = CELL_SIZE) -> None:
        """Create a grid map.

        Args:
            width: Map width in units.
            height: Map height in units.
            cell_size: Edge length of one grid cell in units.
        """
        self.width = width
        self.height = height
        self.cell_size = cell_size

    @property
    def cells_per_side(self) -> int:
        """Number of cells along one side of the map (8 by default)."""
        return self.width // self.cell_size

    def contains(self, point: Sequence[int]) -> bool:
        """Return True when the point lies inside the map bounds.

        Args:
            point: Sequence of two integer coordinates.
        """
        return 0 <= point[0] <= self.width and 0 <= point[1] <= self.height

    def cell_at(self, point: Sequence[int]) -> GridCell:
        """Return the grid cell containing ``point``.

        Args:
            point: Sequence of two integer coordinates.
        """
        last = self.cells_per_side - 1
        gx = min(clamp_coordinate(point[0]) // self.cell_size, last)
        gy = min(clamp_coordinate(point[1]) // self.cell_size, last)
        if is_intersection(point):
            symbol = "+"
        elif is_street(point):
            symbol = "."
        elif is_cell_center(point):
            symbol = "o"
        else:
            symbol = " "
        return GridCell(gx, gy, is_street(point), symbol)


class Path:
    """An ordered sequence of points describing a route."""

    def __init__(self, points: Iterable[Sequence[int]], is_complete: bool = True) -> None:
        """Create a path.

        Args:
            points: Ordered waypoints, starting with the origin.
            is_complete: Whether the planner found a full route.
        """
        self.points: List[Point] = [(int(p[0]), int(p[1])) for p in points]
        self.is_complete = is_complete

    @property
    def length(self) -> int:
        """Total travelled distance along the path (Manhattan segments)."""
        return sum(manhattan(a, b) for a, b in zip(self.points, self.points[1:]))

    @property
    def is_straight(self) -> bool:
        """True when all points share one x or one y coordinate.

        This covers the special case of a target directly above or below
        (or left or right of) the current position.
        """
        if len(self.points) < 2:
            return False
        xs = {p[0] for p in self.points}
        ys = {p[1] for p in self.points}
        return len(xs) == 1 or len(ys) == 1


class PathPlanner:
    """Breadth-first street planner with conflict avoidance.

    The planner searches the half-cell lattice. Only street nodes are
    traversable, except the start and goal nodes, so every route follows the
    streets and makes right-angle turns between them.
    """

    def __init__(self, grid_map: Optional[GridMap] = None,
                 strategy: str = "bfs-street") -> None:
        """Create a planner.

        Args:
            grid_map: Map description; defaults to the 800x800 map.
            strategy: Name of the search strategy (informational).
        """
        self.grid_map = grid_map or GridMap()
        self.strategy = strategy

    def _neighbors(self, node: Point) -> Iterator[Point]:
        """Yield the lattice neighbours of ``node`` that lie on the map."""
        for dx, dy in ((LATTICE_STEP, 0), (-LATTICE_STEP, 0),
                       (0, LATTICE_STEP), (0, -LATTICE_STEP)):
            candidate = (node[0] + dx, node[1] + dy)
            if self.grid_map.contains(candidate):
                yield candidate

    def _search(self, start: Point, goal: Point,
                blocked: Set[Point]) -> Optional[List[Point]]:
        """Run BFS on the lattice from ``start`` to ``goal``.

        Args:
            start: Lattice start node.
            goal: Lattice goal node.
            blocked: Lattice nodes that must not be traversed.

        Returns:
            List of lattice nodes from start to goal, or None if unreachable.
        """
        parents: Dict[Point, Optional[Point]] = {start: None}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            if current == goal:
                break
            for nxt in self._neighbors(current):
                if nxt in parents:
                    continue
                if nxt != goal and (not is_street(nxt) or nxt in blocked):
                    continue
                parents[nxt] = current
                queue.append(nxt)
        if goal not in parents:
            return None
        nodes: List[Point] = []
        node: Optional[Point] = goal
        while node is not None:
            nodes.append(node)
            node = parents[node]
        nodes.reverse()
        return nodes

    def plan(self, start: Sequence[int], goal: Sequence[int],
             blocked: Optional[Iterable[Point]] = None) -> Path:
        """Plan a street route from ``start`` to ``goal``.

        Points occupied by other riders may be passed as ``blocked``. If no
        route exists without them, the planner ignores the conflicts so that
        riders never deadlock.

        Args:
            start: Current position.
            goal: Destination position.
            blocked: Lattice points to avoid when possible.

        Returns:
            A Path whose first point is ``start`` and last point is ``goal``.
        """
        start_pt = (int(start[0]), int(start[1]))
        goal_pt = (int(goal[0]), int(goal[1]))
        if start_pt == goal_pt:
            return Path([start_pt])

        start_node = snap_to_lattice(start_pt)
        goal_node = snap_to_lattice(goal_pt)
        avoid: Set[Point] = set(blocked or ()) - {start_node, goal_node}

        if start_node == goal_node:
            nodes: Optional[List[Point]] = [start_node]
        else:
            nodes = self._search(start_node, goal_node, avoid)
            if nodes is None and avoid:
                nodes = self._search(start_node, goal_node, set())
        if nodes is None:
            return Path([start_pt], is_complete=False)

        points = list(nodes)
        if points[0] != start_pt:
            points.insert(0, start_pt)
        if points[-1] != goal_pt:
            points.append(goal_pt)
        return Path(points)

    def plan_route(self, start: Sequence[int], stops: Sequence[Sequence[int]],
                   blocked: Optional[Iterable[Point]] = None) -> Path:
        """Plan one continuous route through several stops in order.

        Used for the restaurant-to-customer multi-destination route.

        Args:
            start: Starting position.
            stops: Ordered list of destinations.
            blocked: Lattice points to avoid when possible.

        Returns:
            A single Path covering all legs.
        """
        blocked_set = set(blocked or ())
        points: List[Point] = [(int(start[0]), int(start[1]))]
        complete = True
        current = points[0]
        for stop in stops:
            leg = self.plan(current, stop, blocked_set)
            if not leg.is_complete:
                complete = False
            points.extend(leg.points[1:])
            current = points[-1]
        return Path(points, is_complete=complete)
