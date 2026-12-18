"""Grid-based path planning for the 8x8 delivery street network.

Coordinates range over 0..800. Streets are the grid lines at multiples of
100. Each block (cell) has its center at ``(gx * 100 + 50, gy * 100 + 50)``.
Planned routes are lists of axis-aligned waypoints: consecutive points
always share an x or y coordinate, so every leg is a straight street or
block segment. Routes prefer fewer turns through a turn-penalised Dijkstra
search over street intersections.
"""

import heapq
import logging

from config import CELL_SIZE, GRID_SIZE, MAP_SIZE

logger = logging.getLogger(__name__)

_INF = float("inf")


class PathPlanner:
    """Plan street-first routes between positions and block centers."""

    DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))

    def __init__(self, turn_penalty=10):
        """Create a planner.

        Args:
            turn_penalty: Extra cost added for each change of direction,
                used to prefer routes with fewer right-angle turns.
        """
        self.turn_penalty = int(turn_penalty)

    @staticmethod
    def cell_index(x, y):
        """Return the grid cell ``(gx, gy)`` containing a coordinate.

        Coordinates at the far edge (800) are clamped into the last cell.

        Args:
            x: Horizontal coordinate (0-800).
            y: Vertical coordinate (0-800).

        Returns:
            Tuple of cell indices, each in ``0..7``.
        """
        gx = min(max(int(x) // CELL_SIZE, 0), GRID_SIZE - 1)
        gy = min(max(int(y) // CELL_SIZE, 0), GRID_SIZE - 1)
        return gx, gy

    @classmethod
    def cell_center(cls, x, y):
        """Convert a coordinate into the center point of its grid cell.

        Args:
            x: Horizontal coordinate (0-800).
            y: Vertical coordinate (0-800).

        Returns:
            Tuple ``(center_x, center_y)``.
        """
        gx, gy = cls.cell_index(x, y)
        half = CELL_SIZE // 2
        return gx * CELL_SIZE + half, gy * CELL_SIZE + half

    @staticmethod
    def is_intersection(x, y):
        """Return True when both coordinates lie on grid lines."""
        return x % CELL_SIZE == 0 and y % CELL_SIZE == 0

    @staticmethod
    def is_on_street(x, y):
        """Return True when the point lies on any street (grid line)."""
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @classmethod
    def route_length(cls, points):
        """Return the total Manhattan length of a polyline.

        Args:
            points: Sequence of ``(x, y)`` tuples.

        Returns:
            Sum of distances between consecutive points.
        """
        total = 0
        for prev, nxt in zip(points, points[1:]):
            total += cls.manhattan(prev, nxt)
        return total

    def plan_route(self, start, destination):
        """Plan a street-first route from ``start`` to a destination cell.

        The route leaves ``start`` (which may be on a street or in the
        interior of a block), travels along streets to the corner of the
        destination block, then enters the block and stops at its center.
        The start point itself is not included in the result.

        Args:
            start: Current ``(x, y)`` position of the rider.
            destination: ``(x, y)`` point whose grid cell is the target.

        Returns:
            List of ``(x, y)`` waypoints ending at the destination block
            center.
        """
        start = (int(start[0]), int(start[1]))
        gx, gy = self.cell_index(*destination)
        goal = self.cell_center(*destination)
        entry = (gx * CELL_SIZE, gy * CELL_SIZE)
        mid = (gx * CELL_SIZE + CELL_SIZE // 2, gy * CELL_SIZE)

        waypoints = []
        junction = self._leave_start(start, waypoints)
        if junction != entry:
            path = self._intersection_path(junction, entry)
            if not path:
                logger.error("No street path from %s to %s; using L-shape.",
                             junction, entry)
                path = [junction, (entry[0], junction[1]), entry]
            waypoints.extend(path[1:])
        waypoints.append(mid)
        waypoints.append(goal)
        return waypoints

    def _leave_start(self, start, waypoints):
        """Append waypoints that move a rider onto a street intersection.

        Args:
            start: Current position.
            waypoints: List to which leaving waypoints are appended.

        Returns:
            The intersection ``(x, y)`` where the street network is entered.
        """
        x, y = start
        if self.is_intersection(x, y):
            return start

        if y % CELL_SIZE == 0:
            # On a horizontal street, between two intersections.
            x0 = (x // CELL_SIZE) * CELL_SIZE
            x1 = min(x0 + CELL_SIZE, MAP_SIZE)
            target_x = x0 if (x - x0) <= (x1 - x) else x1
            node = (target_x, y)
            waypoints.append(node)
            return node

        if x % CELL_SIZE == 0:
            # On a vertical street, between two intersections.
            y0 = (y // CELL_SIZE) * CELL_SIZE
            y1 = min(y0 + CELL_SIZE, MAP_SIZE)
            target_y = y0 if (y - y0) <= (y1 - y) else y1
            node = (x, target_y)
            waypoints.append(node)
            return node

        # Inside a block: leave through the top street, then the corner.
        gx, gy = self.cell_index(x, y)
        top = (x, gy * CELL_SIZE)
        corner = (gx * CELL_SIZE, gy * CELL_SIZE)
        waypoints.append(top)
        waypoints.append(corner)
        return corner

    def _intersection_path(self, start, goal):
        """Find the least-cost street path between two intersections.

        Uses Dijkstra over ``(intersection, heading)`` states so that each
        change of direction carries the configured turn penalty.

        Args:
            start: Starting intersection ``(x, y)``.
            goal: Target intersection ``(x, y)``.

        Returns:
            List of intersections from ``start`` to ``goal`` inclusive, or
            an empty list when no path exists.
        """
        if start == goal:
            return [start]

        origin = (start, -1)
        best = {origin: 0}
        parent = {}
        heap = [(0, start, -1)]
        found = None

        while heap:
            cost, node, heading = heapq.heappop(heap)
            state = (node, heading)
            if cost > best.get(state, _INF):
                continue
            if node == goal:
                found = state
                break
            for new_heading, (dx, dy) in enumerate(self.DIRECTIONS):
                nx = node[0] + dx * CELL_SIZE
                ny = node[1] + dy * CELL_SIZE
                if not (0 <= nx <= MAP_SIZE and 0 <= ny <= MAP_SIZE):
                    continue
                step = CELL_SIZE
                if heading != -1 and heading != new_heading:
                    step += self.turn_penalty
                new_cost = cost + step
                next_state = ((nx, ny), new_heading)
                if new_cost < best.get(next_state, _INF):
                    best[next_state] = new_cost
                    parent[next_state] = state
                    heapq.heappush(heap, (new_cost, (nx, ny), new_heading))

        if found is None:
            return []

        nodes = []
        state = found
        while True:
            nodes.append(state[0])
            if state == origin:
                break
            state = parent[state]
        nodes.reverse()
        return nodes
