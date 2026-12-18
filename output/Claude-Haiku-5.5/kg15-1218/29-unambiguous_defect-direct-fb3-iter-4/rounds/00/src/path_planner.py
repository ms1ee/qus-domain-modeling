"""Grid-based path planning for riders.

Coordinate conventions:

* The map is 800x800 units, divided into an 8x8 grid of 100-unit cells.
* Streets run along grid lines (``x % 100 == 0`` or ``y % 100 == 0``).
* Restaurants and customers sit at cell centres
  (``x % 100 == 50`` and ``y % 100 == 50``).
* Planning uses a lattice with a 50-unit step. Every lattice node is an
  intersection, a point on a street, or a cell centre.
* Riders move along streets preferentially. Entering or leaving a cell centre
  requires a short off-street segment, which costs more than a street segment.
* Cell centres are dead ends: a route may start or end at one, but never
  passes through one. This prevents riders from cutting through locations.
"""

import heapq
import math

import config as cfg

STREET_COST = 50
OFF_STREET_COST = 80


class PathNotFoundError(RuntimeError):
    """Raised when no route exists between two lattice points."""


def manhattan(a, b):
    """Return the Manhattan distance between two points.

    Args:
        a (tuple[int, int]): First point.
        b (tuple[int, int]): Second point.

    Returns:
        int: ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def snap_to_lattice(point):
    """Snap a point to the nearest lattice node inside the map.

    Args:
        point (tuple[float, float]): Point to snap.

    Returns:
        tuple[int, int]: Lattice-aligned point.
    """
    step = cfg.LATTICE_STEP
    limit = cfg.MAP_SIZE
    x = min(max(int(round(point[0] / step)) * step, 0), limit)
    y = min(max(int(round(point[1] / step)) * step, 0), limit)
    return x, y


def is_location(point):
    """Return True if the point is a restaurant/customer cell centre.

    Args:
        point (tuple[int, int]): Point to test.

    Returns:
        bool: True for cell centres.
    """
    return point[0] % cfg.CELL_SIZE == 50 and point[1] % cfg.CELL_SIZE == 50


def is_street(point):
    """Return True if the point lies on a street grid line.

    Args:
        point (tuple[int, int]): Point to test.

    Returns:
        bool: True when x or y is a multiple of the cell size.
    """
    return point[0] % cfg.CELL_SIZE == 0 or point[1] % cfg.CELL_SIZE == 0


class PathPlanner:
    """Dijkstra-based route planner that prefers street segments."""

    def __init__(self):
        """Create a planner using the configured map size and lattice step."""
        self.size = cfg.MAP_SIZE
        self.step = cfg.LATTICE_STEP

    def neighbors(self, point):
        """Yield the axis-adjacent lattice nodes inside the map.

        Args:
            point (tuple[int, int]): Lattice node.

        Yields:
            tuple[int, int]: Neighbouring lattice nodes.
        """
        x, y = point
        step = self.step
        for dx, dy in ((step, 0), (-step, 0), (0, step), (0, -step)):
            nx, ny = x + dx, y + dy
            if 0 <= nx <= self.size and 0 <= ny <= self.size:
                yield nx, ny

    @staticmethod
    def edge_cost(a, b):
        """Return the traversal cost of an edge, or None if not allowed.

        Args:
            a (tuple[int, int]): One endpoint of the edge.
            b (tuple[int, int]): Adjacent endpoint.

        Returns:
            int | None: Cost along streets, higher cost for off-street edges
            that touch a location, or None when the edge is forbidden.
        """
        if a[1] == b[1]:
            on_street = a[1] % cfg.CELL_SIZE == 0
        else:
            on_street = a[0] % cfg.CELL_SIZE == 0
        if on_street:
            return STREET_COST
        if is_location(a) or is_location(b):
            return OFF_STREET_COST
        return None

    def plan(self, start, goal):
        """Compute a street-preferring route from start to goal.

        Args:
            start (tuple[int, int]): Starting point.
            goal (tuple[int, int]): Destination point.

        Returns:
            list[tuple[int, int]]: Ordered points after ``start`` up to and
            including ``goal``. Empty when start equals goal.

        Raises:
            PathNotFoundError: If the goal cannot be reached.
        """
        start = snap_to_lattice(start)
        goal = snap_to_lattice(goal)
        if start == goal:
            return []

        best = {start: 0}
        prev = {}
        heap = [(0, start)]
        while heap:
            cost, node = heapq.heappop(heap)
            if node == goal:
                break
            if cost > best[node]:
                continue
            if node != start and is_location(node):
                # Cell centres are dead ends: never expand through them.
                continue
            for nxt in self.neighbors(node):
                step_cost = self.edge_cost(node, nxt)
                if step_cost is None:
                    continue
                new_cost = cost + step_cost
                if new_cost < best.get(nxt, math.inf):
                    best[nxt] = new_cost
                    prev[nxt] = node
                    heapq.heappush(heap, (new_cost, nxt))

        if goal not in prev:
            raise PathNotFoundError(f"no route from {start} to {goal}")

        path = []
        node = goal
        while node != start:
            path.append(node)
            node = prev[node]
        path.reverse()
        return path
