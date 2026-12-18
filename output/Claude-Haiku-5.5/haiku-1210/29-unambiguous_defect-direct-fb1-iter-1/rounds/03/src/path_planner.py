"""Grid-based path planning for riders.

The map is an 800x800 unit plane divided into 100x100 cells. Restaurant and
customer locations sit at points whose coordinates are both multiples of
100 (grid intersections). Every other point on a grid line is a road.
Riders can only stand on roads or locations, and they move along the
lattice with a step of ``CONFIG["step"]`` units, so every edge of the
planning graph lies on a street.
"""

from collections import deque

from config import CONFIG


class PathPlanner:
    """Stateless helper providing grid geometry and shortest-path search."""

    @staticmethod
    def is_inside(x, y):
        """Return True if the point lies inside the map bounds.

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        size = CONFIG["map_size"]
        return 0 <= x <= size and 0 <= y <= size

    @staticmethod
    def is_location(x, y):
        """Return True if the point is a restaurant/customer location.

        Locations are points whose x and y are both integer hundreds.

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        cell = CONFIG["grid_cell"]
        return (PathPlanner.is_inside(x, y)
                and x % cell == 0 and y % cell == 0)

    @staticmethod
    def is_street(x, y):
        """Return True if the point lies on a street (grid line).

        A street point has x or y aligned with a grid line.

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        cell = CONFIG["grid_cell"]
        return (PathPlanner.is_inside(x, y)
                and (x % cell == 0 or y % cell == 0))

    @staticmethod
    def snap_to_location(x, y):
        """Snap a point to the nearest grid intersection (location).

        Each coordinate is clamped to ``[0, map_size]`` and rounded to the
        nearest multiple of ``grid_cell``.

        Args:
            x: Raw X coordinate.
            y: Raw Y coordinate.

        Returns:
            Tuple ``(x, y)`` of integer hundreds.
        """
        size = CONFIG["map_size"]
        cell = CONFIG["grid_cell"]

        def _snap(value):
            clamped = min(max(int(value), 0), size)
            snapped = ((clamped + cell // 2) // cell) * cell
            return min(max(snapped, 0), size)

        return _snap(x), _snap(y)

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two points.

        Args:
            a: Point as a sequence ``(x, y)``.
            b: Point as a sequence ``(x, y)``.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def is_aligned(a, b):
        """Return True if two points share a vertical or horizontal line.

        This is the special case where the target is directly above,
        below, left or right of the rider.

        Args:
            a: Point as a sequence ``(x, y)``.
            b: Point as a sequence ``(x, y)``.
        """
        return a[0] == b[0] or a[1] == b[1]

    @classmethod
    def neighbors(cls, node):
        """Yield street neighbours of a lattice node.

        Args:
            node: Lattice point ``(x, y)``.
        """
        step = CONFIG["step"]
        x, y = node
        for nx, ny in ((x + step, y), (x - step, y),
                       (x, y + step), (x, y - step)):
            if cls.is_street(nx, ny):
                yield (nx, ny)

    @classmethod
    def plan(cls, start, goal):
        """Compute a shortest street path from ``start`` to ``goal``.

        Uses breadth-first search on the lattice. Only street edges are
        considered, so the result always follows roads and makes right-angle
        turns where needed. A goal that is not on a street is snapped to the
        nearest location first.

        Args:
            start: Starting point ``(x, y)``.
            goal: Target point ``(x, y)``.

        Returns:
            List of lattice points visited after ``start``, ending with
            ``goal``. Empty if the rider is already there or no path exists.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if not cls.is_street(*goal):
            goal = cls.snap_to_location(*goal)
        if start == goal:
            return []
        if not (cls.is_street(*start) and cls.is_street(*goal)):
            return []

        parents = {start: None}
        queue = deque([start])
        while queue:
            node = queue.popleft()
            if node == goal:
                break
            for neighbour in cls.neighbors(node):
                if neighbour not in parents:
                    parents[neighbour] = node
                    queue.append(neighbour)

        if goal not in parents:
            return []

        path = []
        node = goal
        while node != start:
            path.append(node)
            node = parents[node]
        path.reverse()
        return path

    @classmethod
    def road_points(cls):
        """Return all lattice points that are roads (not locations).

        Returns:
            Sorted list of ``(x, y)`` tuples.
        """
        step = CONFIG["step"]
        size = CONFIG["map_size"]
        points = []
        for x in range(0, size + 1, step):
            for y in range(0, size + 1, step):
                if cls.is_street(x, y) and not cls.is_location(x, y):
                    points.append((x, y))
        return points

    @classmethod
    def spawn_point(cls, index):
        """Return a deterministic starting road point for a rider.

        Args:
            index: Integer used to spread riders across the road network.

        Returns:
            A road point ``(x, y)``.
        """
        points = cls.road_points()
        return points[(int(index) * 7) % len(points)]
