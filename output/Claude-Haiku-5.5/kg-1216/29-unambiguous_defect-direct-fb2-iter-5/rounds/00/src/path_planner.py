"""Grid-based path planning for riders.

The map is 800x800 units divided into an 8x8 grid of 100x100 cells.
Streets are the grid lines: points whose x or y coordinate is a multiple of
100. Restaurants and customers sit at cell centers (x % 100 == 50 and
y % 100 == 50). A location is reached by travelling along a street to the
access point directly below the cell center and then stepping straight up
into the center.
"""

from collections import deque

from config import CELL_SIZE, GRID_SIZE, HALF_CELL, MAP_SIZE


class PathPlanner:
    """Static helpers for grid geometry and route computation."""

    _ROAD_POINTS = None

    @staticmethod
    def in_bounds(x, y):
        """Return True if the point lies inside the map.

        Args:
            x (int): X coordinate.
            y (int): Y coordinate.

        Returns:
            bool: Whether 0 <= x, y <= MAP_SIZE.
        """
        return 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE

    @classmethod
    def is_road(cls, x, y):
        """Return True if the point lies on a street (grid line).

        Args:
            x (int): X coordinate.
            y (int): Y coordinate.

        Returns:
            bool: True when the point is on a road.
        """
        return cls.in_bounds(x, y) and (x % CELL_SIZE == 0 or y % CELL_SIZE == 0)

    @classmethod
    def is_location(cls, x, y):
        """Return True if the point is a restaurant/customer cell center.

        Args:
            x (int): X coordinate.
            y (int): Y coordinate.

        Returns:
            bool: True for cell-center points.
        """
        return (
            cls.in_bounds(x, y)
            and x % CELL_SIZE == HALF_CELL
            and y % CELL_SIZE == HALF_CELL
        )

    @staticmethod
    def cell_center(value):
        """Convert a raw coordinate to the center of its grid cell.

        Uses ``center = (value // 100) * 100 + 50`` with the index clamped to
        the grid so that the upper boundary (800) maps to the last cell.

        Args:
            value (int): Raw coordinate on one axis.

        Returns:
            int: The cell-center coordinate on that axis.
        """
        index = min(GRID_SIZE - 1, max(0, value // CELL_SIZE))
        return index * CELL_SIZE + HALF_CELL

    @classmethod
    def snap_point(cls, x, y):
        """Snap a raw (x, y) point to its grid cell center.

        Args:
            x (int): Raw X coordinate.
            y (int): Raw Y coordinate.

        Returns:
            tuple[int, int]: Cell-center coordinates.
        """
        return cls.cell_center(x), cls.cell_center(y)

    @staticmethod
    def access_point(x, y):
        """Return the street point from which a cell center is entered.

        Args:
            x (int): Cell-center X coordinate.
            y (int): Cell-center Y coordinate.

        Returns:
            tuple[int, int]: The road point directly below the center.
        """
        return x, y - HALF_CELL

    @classmethod
    def road_points(cls):
        """Return every integer point that lies on a street.

        Returns:
            list[tuple[int, int]]: All road points on the map (cached).
        """
        if cls._ROAD_POINTS is None:
            points = []
            for line in range(0, MAP_SIZE + 1, CELL_SIZE):
                for along in range(MAP_SIZE + 1):
                    points.append((along, line))
                    if along % CELL_SIZE != 0:
                        points.append((line, along))
            cls._ROAD_POINTS = points
        return list(cls._ROAD_POINTS)

    @classmethod
    def estimate_distance(cls, start, goal):
        """Estimate the travel distance between two points (Manhattan based).

        Used for fast comparisons when choosing riders. Location endpoints
        add the final 50-unit leg into the cell center.

        Args:
            start (tuple[int, int]): Start point.
            goal (tuple[int, int]): Goal point.

        Returns:
            int: Estimated distance in units.
        """
        def anchor(point):
            if cls.is_location(*point):
                return cls.access_point(*point), HALF_CELL
            return point, 0

        (pa, la), (pb, lb) = anchor(start), anchor(goal)
        return abs(pa[0] - pb[0]) + abs(pa[1] - pb[1]) + la + lb

    @classmethod
    def plan(cls, start, goal):
        """Compute a street-first route from start to goal.

        The returned list contains every unit step after ``start`` up to and
        including ``goal``. Routes follow streets (right-angle turns and
        straight segments). Start/goal cell centers are entered via their
        access point with a straight final leg.

        Args:
            start (tuple[int, int]): Starting point (road or cell center).
            goal (tuple[int, int]): Destination (road or cell center).

        Returns:
            list[tuple[int, int]]: Ordered waypoints; empty if already there.

        Raises:
            ValueError: If a point is out of bounds or off the network.
            RuntimeError: If no route exists (should not happen on this grid).
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        if not cls.in_bounds(*start) or not cls.in_bounds(*goal):
            raise ValueError(f"Points {start} and {goal} must lie within the map")

        path = []
        current = start
        if cls.is_location(*current):
            access = cls.access_point(*current)
            path.extend(cls._straight(current, access))
            current = access
        elif not cls.is_road(*current):
            raise ValueError(f"Point {current} is not on the road network")

        tail = []
        if cls.is_location(*goal):
            target = cls.access_point(*goal)
            tail = cls._straight(target, goal)
        elif cls.is_road(*goal):
            target = goal
        else:
            raise ValueError(f"Point {goal} is not on the road network")

        if current != target:
            path.extend(cls._bfs(current, target))
        path.extend(tail)
        return path

    @staticmethod
    def _straight(origin, end):
        """Return unit steps from origin (exclusive) to end (inclusive).

        Args:
            origin (tuple[int, int]): Start point.
            end (tuple[int, int]): End point sharing an x or y coordinate.

        Returns:
            list[tuple[int, int]]: Intermediate and final points.

        Raises:
            ValueError: If the points are not axis-aligned.
        """
        if origin[0] != end[0] and origin[1] != end[1]:
            raise ValueError("Straight segments must be axis-aligned")
        step_x = (end[0] > origin[0]) - (end[0] < origin[0])
        step_y = (end[1] > origin[1]) - (end[1] < origin[1])
        points = []
        x, y = origin
        while (x, y) != end:
            x += step_x
            y += step_y
            points.append((x, y))
        return points

    @classmethod
    def _bfs(cls, start, target):
        """Breadth-first search over street points.

        Args:
            start (tuple[int, int]): Road point to start from.
            target (tuple[int, int]): Road point to reach.

        Returns:
            list[tuple[int, int]]: Points after start up to target.

        Raises:
            RuntimeError: If the target cannot be reached.
        """
        parents = {start: None}
        queue = deque([start])
        found = False
        while queue:
            node = queue.popleft()
            if node == target:
                found = True
                break
            x, y = node
            for nxt in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if nxt in parents or not cls.is_road(*nxt):
                    continue
                parents[nxt] = node
                queue.append(nxt)
        if not found:
            raise RuntimeError(f"No street route from {start} to {target}")

        path = []
        node = target
        while node != start:
            path.append(node)
            node = parents[node]
        path.reverse()
        return path
