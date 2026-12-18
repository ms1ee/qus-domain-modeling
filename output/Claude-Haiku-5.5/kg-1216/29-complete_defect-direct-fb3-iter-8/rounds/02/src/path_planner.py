"""Grid-based path planning for the 8x8 delivery map.

The city is an 800x800 unit area divided into 8x8 cells of 100x100 units.
Streets run through cell centers, i.e. along the lines x = 50 + 100k and
y = 50 + 100k. Riders always travel along these streets, moving horizontally
first and then vertically (right-angle turns).
"""

import config


class PathPlanner:
    """Stateless helper providing grid conversion, distances and routing."""

    @staticmethod
    def validate_coordinate(value) -> int:
        """Validate that a coordinate is an integer within 0-800.

        Args:
            value: Candidate coordinate.

        Returns:
            The validated integer coordinate.

        Raises:
            ValueError: If the value is not an integer or is out of range.
        """
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"coordinate {value!r} is not an integer")
        if not config.COORD_MIN <= value <= config.COORD_MAX:
            raise ValueError(
                f"coordinate {value} is outside the range "
                f"{config.COORD_MIN}-{config.COORD_MAX}"
            )
        return value

    @staticmethod
    def cell_index(value: int) -> int:
        """Return the grid index (0-7) containing a coordinate.

        Coordinates equal to the map edge (800) are clamped into the last cell.

        Args:
            value: Coordinate in units (0-800).

        Returns:
            Grid index along one axis.
        """
        value = PathPlanner.validate_coordinate(value)
        return min(value // config.CELL_SIZE, config.GRID_SIZE - 1)

    @staticmethod
    def to_cell_center(value: int) -> int:
        """Convert a coordinate to the center of its grid cell.

        Implements ``center = (value // 100) * 100 + 50`` with edge clamping.

        Args:
            value: Coordinate in units (0-800).

        Returns:
            Center coordinate of the containing cell along that axis.
        """
        index = PathPlanner.cell_index(value)
        return index * config.CELL_SIZE + config.CELL_CENTER_OFFSET

    @classmethod
    def to_grid_point(cls, x: int, y: int) -> tuple:
        """Convert a raw ``(x, y)`` point to its grid cell center.

        Args:
            x: Horizontal coordinate (0-800).
            y: Vertical coordinate (0-800).

        Returns:
            Tuple ``(center_x, center_y)``.
        """
        return cls.to_cell_center(x), cls.to_cell_center(y)

    @staticmethod
    def cell_center(grid_x: int, grid_y: int) -> tuple:
        """Return the center point of grid cell ``(grid_x, grid_y)``.

        Args:
            grid_x: Column index (0-7).
            grid_y: Row index (0-7).

        Returns:
            Tuple ``(center_x, center_y)``.

        Raises:
            ValueError: If the indices are outside the grid.
        """
        for index in (grid_x, grid_y):
            if not 0 <= index < config.GRID_SIZE:
                raise ValueError(f"grid index {index} is outside the grid")
        return (grid_x * config.CELL_SIZE + config.CELL_CENTER_OFFSET,
                grid_y * config.CELL_SIZE + config.CELL_CENTER_OFFSET)

    @staticmethod
    def manhattan(a: tuple, b: tuple) -> int:
        """Return the Manhattan (street-following) distance between two points.

        Args:
            a: First point ``(x, y)``.
            b: Second point ``(x, y)``.

        Returns:
            Distance in units.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def is_on_street(point: tuple) -> bool:
        """Return True if a point lies on a street line.

        Args:
            point: Point ``(x, y)``.

        Returns:
            True when x or y is aligned with a street through cell centers.
        """
        offset = config.CELL_CENTER_OFFSET
        size = config.CELL_SIZE
        return point[0] % size == offset or point[1] % size == offset

    @staticmethod
    def is_aligned(a: tuple, b: tuple) -> bool:
        """Return True if two points share a row or column (straight line).

        Args:
            a: First point.
            b: Second point.

        Returns:
            True when the points are directly above/below or left/right.
        """
        return a[0] == b[0] or a[1] == b[1]

    @staticmethod
    def next_position(current: tuple, goal: tuple, speed: int) -> tuple:
        """Compute the position after one tick of street-constrained movement.

        Movement is horizontal first, then vertical. The rider never moves
        past the goal and uses at most ``speed`` units in one tick. When the
        goal is directly above or below the rider, only vertical movement
        occurs (special straight-line case).

        Args:
            current: Current position ``(x, y)``.
            goal: Target position ``(x, y)``.
            speed: Maximum distance in units for this tick.

        Returns:
            New position ``(x, y)``.
        """
        x, y = current
        goal_x, goal_y = goal
        budget = max(0, int(speed))
        if x != goal_x and budget > 0:
            step = min(budget, abs(goal_x - x))
            x += step if goal_x > x else -step
            budget -= step
        if y != goal_y and budget > 0:
            step = min(budget, abs(goal_y - y))
            y += step if goal_y > y else -step
        return x, y

    @classmethod
    def plan_route(cls, start: tuple, stops: list) -> list:
        """Build a continuous street route visiting ``stops`` in order.

        Each leg uses one right-angle corner placed on the horizontal street
        through the current position, so the route always follows streets.
        This is used for the continuous restaurant-to-customer path.

        Args:
            start: Starting point ``(x, y)``.
            stops: Ordered list of destination points.

        Returns:
            List of waypoints including the start point.
        """
        current = tuple(start)
        route = [current]
        for stop in stops:
            stop = tuple(stop)
            if current[0] != stop[0] and current[1] != stop[1]:
                route.append((stop[0], current[1]))
            route.append(stop)
            current = stop
        return route
