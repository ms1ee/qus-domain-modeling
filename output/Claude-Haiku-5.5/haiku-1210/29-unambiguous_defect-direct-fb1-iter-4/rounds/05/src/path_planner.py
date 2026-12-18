"""Grid-based path planning for riders on the 800x800 street map.

The map is an 8x8 grid of 100x100 cells. Street lines are the points whose
x or y coordinate is a multiple of 100. Restaurants and customers sit at the
centre of a cell (``x % 100 == 50`` and ``y % 100 == 50``). A rider reaching a
cell centre leaves the street network with a straight move through the cell
interior, which is the "special case" handled by this module.
"""

import logging
import random
from collections import deque

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
HALF_CELL = 50
GRID_DIM = MAP_SIZE // CELL_SIZE  # 8 cells per side

_DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def in_bounds(point):
    """Return True when ``point`` lies inside the 0..800 map range."""
    x, y = point
    return 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE


def is_road(point):
    """Return True when ``point`` lies on a street (grid line)."""
    x, y = point
    return in_bounds(point) and (x % CELL_SIZE == 0 or y % CELL_SIZE == 0)


def manhattan(a, b):
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def to_cell_center(x, y):
    """Snap an arbitrary map coordinate to the centre of its grid cell.

    Coordinates are clamped to the map, so 800 maps to the last cell.

    Args:
        x: Horizontal coordinate (0-800).
        y: Vertical coordinate (0-800).

    Returns:
        Tuple ``(center_x, center_y)`` where ``center_x = col * 100 + 50``.
    """
    col = min(max(x, 0) // CELL_SIZE, GRID_DIM - 1)
    row = min(max(y, 0) // CELL_SIZE, GRID_DIM - 1)
    return (col * CELL_SIZE + HALF_CELL, row * CELL_SIZE + HALF_CELL)


def straight_line(a, b):
    """Return the unit steps from ``a`` (excluded) to ``b`` (included).

    Both points must share an x or a y coordinate.

    Raises:
        ValueError: If the points are not axis-aligned.
    """
    ax, ay = a
    bx, by = b
    if ax != bx and ay != by:
        raise ValueError(f"Points {a} and {b} are not axis-aligned")
    dx = (bx > ax) - (bx < ax)
    dy = (by > ay) - (by < ay)
    points = []
    x, y = ax, ay
    while (x, y) != (bx, by):
        x += dx
        y += dy
        points.append((x, y))
    return points


class PathPlanner:
    """Breadth-first path planner over the street network.

    Paths are returned as unit-step point lists excluding the start point and
    ending at the goal. Off-street start or goal points (cell centres) are
    connected to the nearest street by a straight segment through the cell.
    """

    def road_neighbors(self, point):
        """Yield the street points adjacent to ``point``."""
        x, y = point
        for dx, dy in _DIRECTIONS:
            candidate = (x + dx, y + dy)
            if is_road(candidate):
                yield candidate

    def random_road_point(self, occupied=()):
        """Pick a random street point that is not in ``occupied``.

        Args:
            occupied: Collection of points that must be avoided.

        Returns:
            A street point ``(x, y)``.
        """
        for _ in range(1000):
            if random.random() < 0.5:
                x = random.randrange(0, MAP_SIZE + 1, CELL_SIZE)
                y = random.randint(0, MAP_SIZE)
            else:
                y = random.randrange(0, MAP_SIZE + 1, CELL_SIZE)
                x = random.randint(0, MAP_SIZE)
            if (x, y) not in occupied:
                return (x, y)
        return (0, 0)

    def _access_points(self, point, outward):
        """Map a point to the reachable street points and connecting segments.

        Args:
            point: Start or goal point.
            outward: True when ``point`` is the start of the route.

        Returns:
            Dict mapping a street root point to the segment that connects
            ``point`` with that root.
        """
        if is_road(point):
            return {point: []}
        x, y = point
        xl = x // CELL_SIZE * CELL_SIZE
        yl = y // CELL_SIZE * CELL_SIZE
        candidates = [(xl, y), (xl + CELL_SIZE, y), (x, yl), (x, yl + CELL_SIZE)]
        result = {}
        for cand in candidates:
            if not is_road(cand):
                continue
            if outward:
                result[cand] = straight_line(point, cand)
            else:
                result[cand] = straight_line(cand, point)
        return result

    def _search(self, sources, targets, blocked):
        """Multi-source BFS from the source roots to any target root.

        Args:
            sources: Dict of source roots (values unused here).
            targets: Dict of target roots.
            blocked: Set of street points that must not be entered.

        Returns:
            List of street points from a source root to a target root, or
            None when no path exists.
        """
        parent = {}
        queue = deque()
        for root in sources:
            parent[root] = None
            queue.append(root)
        found = None
        while queue:
            current = queue.popleft()
            if current in targets:
                found = current
                break
            for nxt in self.road_neighbors(current):
                if nxt in parent:
                    continue
                if blocked and nxt in blocked and nxt not in targets:
                    continue
                parent[nxt] = current
                queue.append(nxt)
        if found is None:
            return None
        chain = []
        node = found
        while node is not None:
            chain.append(node)
            node = parent[node]
        chain.reverse()
        return chain

    def plan(self, start, goal, blocked=None):
        """Plan a unit-step route from ``start`` to ``goal``.

        Prefers streets. If a route avoiding ``blocked`` does not exist, the
        planner falls back to a route that ignores the blocked points.

        Args:
            start: Current position ``(x, y)``.
            goal: Destination ``(x, y)``.
            blocked: Optional set of points occupied by other riders.

        Returns:
            List of points (excluding ``start``, including ``goal``).
            Empty when the start already equals the goal or no path exists.
        """
        start = tuple(start)
        goal = tuple(goal)
        if start == goal:
            return []
        sources = self._access_points(start, outward=True)
        targets = self._access_points(goal, outward=False)
        chain = None
        if blocked:
            chain = self._search(sources, targets, set(blocked))
        if chain is None:
            chain = self._search(sources, targets, None)
        if chain is None:
            logger.warning("No path found from %s to %s", start, goal)
            return []
        prefix = sources[chain[0]]
        suffix = targets[chain[-1]]
        return list(prefix) + chain[1:] + list(suffix)
