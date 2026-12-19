"""Grid-based path planning for riders on the street network.

Streets are the grid lines where ``x % 100 == 0`` or ``y % 100 == 0``.
Restaurant and customer locations are road intersections (integer
hundreds). Riders always stay on roads, so every route is a sequence of
horizontal and vertical segments with right-angle turns only.

Deadlock and conflict handling: riders do not block one another (several
riders may share a street), so a waiting cycle can never form. Routes are
computed deterministically, which keeps simultaneous riders predictable.
"""

import logging
import random
from collections import deque

import config

logger = logging.getLogger(__name__)

CELL = config.CELL_SIZE
SIZE = config.MAP_SIZE


class PathPlanner:
    """Plans axis-aligned routes along the 800x800 street grid."""

    @staticmethod
    def _clamp(value):
        """Clamp a coordinate into the map range ``[0, MAP_SIZE]``."""
        return max(0, min(SIZE, int(value)))

    @staticmethod
    def _round_to_cell(value):
        """Round a coordinate to the nearest multiple of ``CELL_SIZE``."""
        return ((int(value) + CELL // 2) // CELL) * CELL

    @classmethod
    def snap_location(cls, x, y):
        """Convert raw user coordinates into a valid intersection.

        Args:
            x: Raw x coordinate.
            y: Raw y coordinate.

        Returns:
            Tuple ``(x, y)`` of multiples of 100 within the map bounds.
        """
        return (cls._clamp(cls._round_to_cell(x)),
                cls._clamp(cls._round_to_cell(y)))

    @staticmethod
    def is_intersection(point):
        """Return True if ``point`` is a road intersection (integer hundreds)."""
        x, y = point
        return x % CELL == 0 and y % CELL == 0

    @staticmethod
    def is_road(point):
        """Return True if ``point`` lies inside the map on a street."""
        x, y = point
        if not (0 <= x <= SIZE and 0 <= y <= SIZE):
            return False
        return x % CELL == 0 or y % CELL == 0

    @classmethod
    def nearest_road_point(cls, x, y):
        """Return the closest road point to ``(x, y)``.

        Points that are already on a street are returned unchanged (after
        clamping). Points inside a block are moved onto the nearest
        horizontal street by rounding ``y``.
        """
        x = cls._clamp(x)
        y = cls._clamp(y)
        if x % CELL == 0 or y % CELL == 0:
            return (x, y)
        return (x, cls._clamp(cls._round_to_cell(y)))

    @staticmethod
    def random_intersection(rng=random):
        """Return a random road intersection (integer-hundred point)."""
        steps = SIZE // CELL
        return (rng.randint(0, steps) * CELL, rng.randint(0, steps) * CELL)

    @staticmethod
    def random_road_point(rng=random):
        """Return a random mid-block road point.

        The point lies on a street (one coordinate is a multiple of 100)
        but is not an integer-hundred location, so it is a valid starting
        position for a rider.
        """
        steps = SIZE // CELL
        if rng.random() < 0.5:
            # Point on a horizontal street, between two intersections.
            return (rng.randint(0, steps - 1) * CELL + CELL // 2,
                    rng.randint(0, steps) * CELL)
        # Point on a vertical street, between two intersections.
        return (rng.randint(0, steps) * CELL,
                rng.randint(0, steps - 1) * CELL + CELL // 2)

    @staticmethod
    def _neighbors(node):
        """Yield the intersections adjacent to ``node`` along the streets."""
        x, y = node
        for dx, dy in ((CELL, 0), (-CELL, 0), (0, CELL), (0, -CELL)):
            nx, ny = x + dx, y + dy
            if 0 <= nx <= SIZE and 0 <= ny <= SIZE:
                yield (nx, ny)

    @staticmethod
    def _entry_points(point):
        """Return the intersections reachable from a road point.

        Returns:
            List of ``(intersection, offset)`` pairs, where ``offset`` is the
            distance from ``point`` to that intersection along the street.
        """
        x, y = point
        if x % CELL == 0 and y % CELL == 0:
            return [(point, 0)]
        if x % CELL == 0:
            low_y = (y // CELL) * CELL
            low = (x, low_y)
            high = (x, low_y + CELL)
            return [(low, y - low_y), (high, high[1] - y)]
        low_x = (x // CELL) * CELL
        low = (low_x, y)
        high = (low_x + CELL, y)
        return [(low, x - low_x), (high, high[0] - x)]

    @classmethod
    def _bfs_intersections(cls, src, dst):
        """Breadth-first search over the intersection graph.

        Returns:
            List of intersections from ``src`` to ``dst`` (inclusive) with
            the minimum number of street blocks. Ties are broken by the
            neighbour order, which favours horizontal movement first.
        """
        if src == dst:
            return [src]
        parents = {src: None}
        queue = deque([src])
        while queue:
            node = queue.popleft()
            if node == dst:
                break
            for nb in cls._neighbors(node):
                if nb not in parents:
                    parents[nb] = node
                    queue.append(nb)
        path = []
        node = dst
        while node is not None:
            path.append(node)
            node = parents[node]
        path.reverse()
        return path

    def plan(self, start, goal):
        """Plan an axis-aligned route from ``start`` to ``goal``.

        Special cases:
            * Start and goal on the same street line: a straight move
              (for example directly above or below the target).
            * Start or goal inside a block: the route first enters the
              street, then follows intersections, then leaves at the goal.

        Args:
            start: ``(x, y)`` current position.
            goal: ``(x, y)`` destination.

        Returns:
            List of waypoints excluding ``start`` and including ``goal``.
            Consecutive waypoints differ in exactly one coordinate.
        """
        start = self.nearest_road_point(*start)
        goal = self.nearest_road_point(*goal)
        if start == goal:
            return []
        if ((start[0] == goal[0] and start[0] % CELL == 0)
                or (start[1] == goal[1] and start[1] % CELL == 0)):
            return [goal]

        best = None
        for s_pt, s_off in self._entry_points(start):
            for g_pt, g_off in self._entry_points(goal):
                inter = self._bfs_intersections(s_pt, g_pt)
                cost = s_off + (len(inter) - 1) * CELL + g_off
                if best is None or cost < best[0]:
                    best = (cost, inter)

        points = [start] + best[1] + [goal]
        path = []
        prev = start
        for point in points[1:]:
            if point != prev:
                path.append(point)
                prev = point
        logger.debug("Planned path %s -> %s: %s", start, goal, path)
        return path

    def plan_route(self, start, stops):
        """Plan a continuous route through several destinations in order.

        Args:
            start: ``(x, y)`` starting position.
            stops: Sequence of ``(x, y)`` destinations, e.g. restaurant
                then customer.

        Returns:
            List of points beginning with the (snapped) start position.
        """
        current = self.nearest_road_point(*start)
        route = [current]
        for stop in stops:
            route.extend(self.plan(current, stop))
            current = route[-1]
        return route

    @staticmethod
    def path_length(points):
        """Return the total Manhattan length of a polyline of points."""
        return sum(abs(b[0] - a[0]) + abs(b[1] - a[1])
                   for a, b in zip(points, points[1:]))
