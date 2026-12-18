"""Grid-based path planning for the 8x8 street network.

The street network consists of the intersections (x, y) where both coordinates
are multiples of 100 within 0-800, and the streets connecting adjacent
intersections. Because every grid line is a street, all paths are composed of
axis-aligned moves between intersections, which yields street-priority
movement with right-angle turns.

Coordinate decision: restaurant and customer points are snapped to the nearest
intersection (points at integer hundreds), so that every destination lies on a
road and can be reached by riders.
"""

import heapq
import itertools
import random

import config

DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))


class PathPlanner:
    """Pathfinding helper operating on the intersection grid.

    All methods are class-level utilities; no per-instance state is required.
    """

    step = config.NODE_STEP
    limit = config.MAP_SIZE

    @classmethod
    def _snap_axis(cls, value):
        """Snap one coordinate to the nearest multiple of the grid step.

        Args:
            value: Raw coordinate value.

        Returns:
            Integer coordinate in ``[0, MAP_SIZE]`` that is a multiple of the step.
        """
        snapped = int(round(int(value) / cls.step)) * cls.step
        return max(0, min(cls.limit, snapped))

    @classmethod
    def snap_to_road(cls, x, y):
        """Adjust arbitrary coordinates to the nearest street intersection.

        Args:
            x: Horizontal coordinate (any integer; clamped to 0-800).
            y: Vertical coordinate (any integer; clamped to 0-800).

        Returns:
            Tuple ``(x, y)`` of intersection coordinates.
        """
        return cls._snap_axis(x), cls._snap_axis(y)

    @staticmethod
    def is_intersection(x, y):
        """Return True when (x, y) is a street intersection (both coords multiples of 100)."""
        return x % config.NODE_STEP == 0 and y % config.NODE_STEP == 0

    @staticmethod
    def is_on_road(x, y):
        """Return True when (x, y) lies on any street (x or y on a grid line)."""
        return x % config.NODE_STEP == 0 or y % config.NODE_STEP == 0

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two points.

        Args:
            a: Tuple ``(x, y)``.
            b: Tuple ``(x, y)``.

        Returns:
            Integer distance ``|ax - bx| + |ay - by|``.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @classmethod
    def random_intersection(cls):
        """Return a random street intersection, used to place new riders."""
        return (random.randrange(0, cls.limit + 1, cls.step),
                random.randrange(0, cls.limit + 1, cls.step))

    @classmethod
    def _in_bounds(cls, node):
        return 0 <= node[0] <= cls.limit and 0 <= node[1] <= cls.limit

    @classmethod
    def find_path(cls, start, goal, blocked=None):
        """Compute a street path between two intersections.

        Special cases handled:
          * Start and goal already equal: returns ``[goal]`` (zero-length leg).
          * Goal directly above/below/left/right of start: a straight run is used
            when it is not blocked.
          * Otherwise a turn-minimising Dijkstra search is performed, avoiding
            ``blocked`` nodes (occupied by idle riders) when possible to reduce
            path conflicts; if no unblocked route exists the blocked set is ignored.

        Args:
            start: Tuple ``(x, y)`` intersection where the route begins.
            goal: Tuple ``(x, y)`` intersection where the route ends.
            blocked: Optional iterable of intersections to avoid.

        Returns:
            List of ``(x, y)`` waypoints excluding ``start`` and ending at ``goal``.

        Raises:
            ValueError: If either point is not an intersection or no path exists.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if not (cls.is_intersection(*start) and cls.is_intersection(*goal)):
            raise ValueError(f"path endpoints must be intersections: {start} -> {goal}")
        if start == goal:
            return [goal]

        blocked = set(blocked or ())
        blocked.discard(goal)
        blocked.discard(start)

        straight = cls._straight_path(start, goal, blocked)
        if straight is not None:
            return straight

        path = cls._dijkstra(start, goal, blocked)
        if path is None:
            path = cls._dijkstra(start, goal, set())
        if path is None:
            raise ValueError(f"no street path from {start} to {goal}")
        return path

    @classmethod
    def _straight_path(cls, start, goal, blocked):
        """Return a straight-line route when start and goal share a grid line."""
        if start[0] != goal[0] and start[1] != goal[1]:
            return None
        dx = 0 if start[0] == goal[0] else (cls.step if goal[0] > start[0] else -cls.step)
        dy = 0 if start[1] == goal[1] else (cls.step if goal[1] > start[1] else -cls.step)
        nodes = []
        node = start
        while node != goal:
            node = (node[0] + dx, node[1] + dy)
            if node in blocked and node != goal:
                return None
            nodes.append(node)
        return nodes

    @classmethod
    def _dijkstra(cls, start, goal, blocked):
        """Search for the path minimising (steps, turns) over (node, direction) states."""
        counter = itertools.count()
        heap = [(0, 0, next(counter), start, None, None)]
        parents = {}
        while heap:
            steps, turns, _, node, direction, parent = heapq.heappop(heap)
            key = (node, direction)
            if key in parents:
                continue
            parents[key] = parent
            if node == goal:
                return cls._reconstruct(key, parents, start)
            for d in DIRECTIONS:
                nxt = (node[0] + d[0] * cls.step, node[1] + d[1] * cls.step)
                if not cls._in_bounds(nxt) or nxt in blocked:
                    continue
                if (nxt, d) in parents:
                    continue
                turn = 1 if direction is not None and d != direction else 0
                heapq.heappush(heap, (steps + 1, turns + turn, next(counter), nxt, d, key))
        return None

    @staticmethod
    def _reconstruct(key, parents, start):
        """Rebuild the node sequence from the parent chain, excluding the start."""
        nodes = []
        while key is not None:
            nodes.append(key[0])
            key = parents[key]
        nodes.reverse()
        return [node for node in nodes if node != start]

    @staticmethod
    def path_length(start, points):
        """Return the total Manhattan length of a polyline.

        Args:
            start: Tuple ``(x, y)`` where the polyline begins.
            points: Sequence of ``(x, y)`` waypoints.

        Returns:
            Integer total distance in map units.
        """
        total = 0
        prev = tuple(start)
        for point in points:
            total += PathPlanner.manhattan(prev, point)
            prev = point
        return total
