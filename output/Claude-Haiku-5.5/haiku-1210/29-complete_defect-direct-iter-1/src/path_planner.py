"""Grid-based path planning for the 8x8 delivery map.

The map is a grid of 100x100 unit cells. Riders travel along streets, that
is, along lines whose x or y coordinate matches a cell centre. Routes are
right-angle L-shapes or straight lines, so every leg moves along one axis.
"""

import config


class PathPlanner:
    """Stateless helper that plans street-following routes on the grid."""

    @staticmethod
    def cell_index(value):
        """Return the grid index (0..grid_size-1) containing a coordinate.

        Out-of-range values are clamped to the nearest boundary cell.

        Args:
            value: Coordinate in map units.

        Returns:
            Integer cell index along one axis.
        """
        cell = config.SETTINGS["cell_size"]
        limit = config.SETTINGS["grid_size"] - 1
        index = int(value) // cell
        return max(0, min(index, limit))

    @classmethod
    def to_cell_center(cls, value):
        """Convert a coordinate to the centre of its grid cell.

        Implements ``center = (value // 100) * 100 + 50``.

        Args:
            value: Coordinate in map units.

        Returns:
            Centre coordinate of the containing cell.
        """
        cell = config.SETTINGS["cell_size"]
        return cls.cell_index(value) * cell + cell // 2

    @classmethod
    def grid_center(cls, x, y):
        """Return the grid-centre point for an arbitrary map point.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            Tuple ``(center_x, center_y)``.
        """
        return cls.to_cell_center(x), cls.to_cell_center(y)

    @classmethod
    def cell_of(cls, x, y):
        """Return the ``(column, row)`` grid cell containing a point.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            Tuple ``(cell_x, cell_y)``.
        """
        return cls.cell_index(x), cls.cell_index(y)

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan (street) distance between two points.

        Args:
            a: Point ``(x, y)``.
            b: Point ``(x, y)``.

        Returns:
            Integer distance in map units.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def is_straight(a, b):
        """Return True when two points share an x or y coordinate.

        This covers the special case where the target is directly above,
        below, or beside the rider, in which case a straight move is used.

        Args:
            a: Point ``(x, y)``.
            b: Point ``(x, y)``.
        """
        return a[0] == b[0] or a[1] == b[1]

    @staticmethod
    def is_valid_point(point):
        """Return True when a point lies inside the map boundaries.

        Args:
            point: Point ``(x, y)``.
        """
        size = config.SETTINGS["map_size"]
        return all(0 <= v <= size for v in point)

    @classmethod
    def plan(cls, start, goal, horizontal_first=True):
        """Plan a street-following route from ``start`` to ``goal``.

        Args:
            start: Starting point ``(x, y)``.
            goal: Destination point ``(x, y)``.
            horizontal_first: Choose the corner reached by moving horizontally
                first when True, vertically first otherwise.

        Returns:
            List of waypoints ending at ``goal``. Empty if already there.
        """
        start = (start[0], start[1])
        goal = (goal[0], goal[1])
        if start == goal:
            return []
        if cls.is_straight(start, goal):
            return [goal]
        if horizontal_first:
            corner = (goal[0], start[1])
        else:
            corner = (start[0], goal[1])
        return [corner, goal]

    @classmethod
    def choose_path(cls, start, goal, occupied=()):
        """Plan a route that avoids the corner occupied by other riders.

        Horizontal-first L-shapes are preferred. If that corner is occupied,
        the vertical-first L-shape is used. If both are blocked, the default
        route is returned and the rider will wait at the conflict point.

        Args:
            start: Starting point ``(x, y)``.
            goal: Destination point ``(x, y)``.
            occupied: Iterable of points currently occupied by other riders.

        Returns:
            List of waypoints ending at ``goal``.
        """
        occupied = set(occupied)
        horizontal = cls.plan(start, goal, True)
        if not horizontal or cls.is_straight(start, goal):
            return horizontal
        if horizontal[0] not in occupied:
            return horizontal
        vertical = cls.plan(start, goal, False)
        if vertical[0] not in occupied:
            return vertical
        return horizontal

    @classmethod
    def plan_route(cls, start, stops):
        """Plan a continuous route through an ordered list of stops.

        Args:
            start: Starting point ``(x, y)``.
            stops: Ordered list of destination points.

        Returns:
            Concatenated list of waypoints.
        """
        waypoints = []
        current = start
        for stop in stops:
            waypoints.extend(cls.plan(current, stop))
            current = stop
        return waypoints
