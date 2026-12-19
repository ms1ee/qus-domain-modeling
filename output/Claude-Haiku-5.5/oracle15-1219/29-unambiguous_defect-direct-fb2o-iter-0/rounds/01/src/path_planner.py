"""Grid geometry helpers and grid-based route planning.

The city is an 800x800 unit map divided into an 8x8 grid of 100-unit cells.
Streets run along grid lines (a coordinate that is a multiple of 100).
Restaurants and customers are placed at cell centres produced by
``to_grid_center`` (e.g. (50, 50), (150, 50)). Routes are planned on a
lattice of 50-unit road nodes, so a rider always travels along streets and
makes right-angle turns. Turns are slightly penalised so that straight
movement is preferred.
"""

import heapq
import random
from typing import Iterable, List, Optional, Sequence, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = 8
ROAD_STEP = 50
TURN_PENALTY = 0.1
NO_DIRECTION = (0, 0)
DIRECTIONS = ((ROAD_STEP, 0), (-ROAD_STEP, 0), (0, ROAD_STEP), (0, -ROAD_STEP))


def to_grid_center(value: int) -> int:
    """Convert a raw 0-800 coordinate to the centre of its 100-unit cell.

    Uses ``center = (value // 100) * 100 + 50``. Values outside the map are
    clamped to the nearest valid cell.

    Args:
        value: Raw coordinate on one axis.

    Returns:
        The cell-centre coordinate on the same axis.
    """
    index = int(value) // CELL_SIZE
    index = min(max(index, 0), GRID_DIM - 1)
    return index * CELL_SIZE + CELL_SIZE // 2


def in_bounds(point: Sequence[int]) -> bool:
    """Return True if ``point`` lies inside the 800x800 map."""
    x, y = point
    return 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE


def is_road(point: Sequence[int]) -> bool:
    """Return True if ``point`` is a street point.

    A point is on a street when its x or y coordinate lies on a grid line
    (a multiple of 100).
    """
    x, y = point
    return in_bounds(point) and (x % CELL_SIZE == 0 or y % CELL_SIZE == 0)


def is_cell_center(point: Sequence[int]) -> bool:
    """Return True if ``point`` is a cell centre (restaurant/customer spot)."""
    x, y = point
    return in_bounds(point) and x % CELL_SIZE == 50 and y % CELL_SIZE == 50


def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def road_neighbors(point: Sequence[int]) -> List[Point]:
    """Return the street points one ROAD_STEP away from ``point``."""
    result = []
    for dx, dy in DIRECTIONS:
        nxt = (point[0] + dx, point[1] + dy)
        if is_road(nxt):
            result.append(nxt)
    return result


def _compute_road_nodes() -> Tuple[Point, ...]:
    """Build the tuple of every street node on the 50-unit lattice."""
    nodes = []
    for x in range(0, MAP_SIZE + 1, ROAD_STEP):
        for y in range(0, MAP_SIZE + 1, ROAD_STEP):
            if is_road((x, y)):
                nodes.append((x, y))
    return tuple(nodes)


_ROAD_NODES = _compute_road_nodes()


class PathPlanner:
    """Grid-based path planner.

    All methods are static; the planner keeps no state. It prefers streets
    (only road nodes are traversed), supports right-angle turns, and handles
    start points that are cell centres (restaurants/customers) by beginning
    the route from one of their adjacent streets.
    """

    @staticmethod
    def road_nodes() -> List[Point]:
        """Return a list of all street nodes on the map."""
        return list(_ROAD_NODES)

    @staticmethod
    def random_road_node(exclude: Optional[Iterable[Point]] = None) -> Point:
        """Pick a random street node, avoiding nodes in ``exclude`` if possible.

        Args:
            exclude: Points to avoid (for example, occupied positions).

        Returns:
            A street point ``(x, y)``.
        """
        excluded = set(exclude) if exclude else set()
        candidates = [p for p in _ROAD_NODES if p not in excluded]
        if not candidates:
            candidates = list(_ROAD_NODES)
        return random.choice(candidates)

    @staticmethod
    def plan_route(start: Sequence[int], target: Sequence[int]) -> Optional[List[Point]]:
        """Compute the list of waypoints from ``start`` to ``target``.

        The returned list excludes ``start`` and ends with ``target``. The
        search is a Dijkstra variant over (node, direction) states where a
        turn costs slightly more than going straight.

        Args:
            start: Current position (a street point or a cell centre).
            target: Destination (normally a cell centre).

        Returns:
            Ordered list of points to visit, an empty list if already at the
            target, or None if no route exists.
        """
        start = (int(start[0]), int(start[1]))
        target = (int(target[0]), int(target[1]))
        if start == target:
            return []
        if not in_bounds(start) or not in_bounds(target):
            return None

        sources = [start] if is_road(start) else road_neighbors(start)
        if not sources:
            return None
        goals = {target} if is_road(target) else set(road_neighbors(target))
        if not goals:
            return None

        best = {}
        parent = {}
        heap = []
        for src in sources:
            state = (src, NO_DIRECTION)
            best[state] = 0.0
            parent[state] = None
            heapq.heappush(heap, (0.0, src, NO_DIRECTION))

        while heap:
            cost, node, direction = heapq.heappop(heap)
            state = (node, direction)
            if cost > best.get(state, float("inf")):
                continue
            if node in goals:
                return PathPlanner._build_path(state, parent, start, target)
            for step in DIRECTIONS:
                nxt = (node[0] + step[0], node[1] + step[1])
                if not is_road(nxt):
                    continue
                turn = direction != NO_DIRECTION and direction != step
                new_cost = cost + 1.0 + (TURN_PENALTY if turn else 0.0)
                nstate = (nxt, step)
                if new_cost < best.get(nstate, float("inf")):
                    best[nstate] = new_cost
                    parent[nstate] = state
                    heapq.heappush(heap, (new_cost, nxt, step))
        return None

    @staticmethod
    def _build_path(state, parent, start: Point, target: Point) -> List[Point]:
        """Reconstruct the waypoint list from the Dijkstra parent map."""
        nodes: List[Point] = []
        current = state
        while current is not None:
            nodes.append(current[0])
            current = parent[current]
        nodes.reverse()
        if is_road(start) and nodes and nodes[0] == start:
            nodes = nodes[1:]
        if not nodes or nodes[-1] != target:
            nodes.append(target)
        return nodes
