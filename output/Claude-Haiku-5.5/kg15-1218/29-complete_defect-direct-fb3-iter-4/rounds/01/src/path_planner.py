"""Grid-based path planning for riders.

Routes always follow streets: each leg is axis-aligned and turns happen at
right angles. The planner handles special cases such as a target located
directly above or below (or beside) the rider, and avoids corners that are
currently occupied by other riders when an alternative exists.
"""

from grid import is_street, manhattan


class PathPlanner:
    """Stateless helper that computes street-following routes."""

    @staticmethod
    def is_direct(start, goal):
        """Return True when start and goal share an x or y coordinate.

        This is the "directly above / below / beside" special case: the
        route is a single straight segment with no corner.

        Args:
            start: Tuple ``(x, y)`` of the current position.
            goal: Tuple ``(x, y)`` of the destination.

        Returns:
            True if the two points are aligned on a street line.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    @staticmethod
    def path_length(start, goal):
        """Return the length of the street route between two points.

        Args:
            start: Tuple ``(x, y)``.
            goal: Tuple ``(x, y)``.

        Returns:
            The Manhattan distance, which equals the street route length.
        """
        return manhattan(start, goal)

    @staticmethod
    def route_length(start, waypoints):
        """Return the total length of a route described by waypoints.

        Args:
            start: Tuple ``(x, y)`` where the route begins.
            waypoints: Ordered list of tuples ``(x, y)``.

        Returns:
            Sum of Manhattan distances between consecutive points.
        """
        total = 0
        current = tuple(start)
        for point in waypoints:
            total += manhattan(current, point)
            current = tuple(point)
        return total

    @staticmethod
    def plan(start, goal, occupied=None):
        """Compute the waypoints from ``start`` to ``goal``.

        The returned list excludes ``start`` and ends with ``goal``. An empty
        list means the rider is already at the goal.

        Args:
            start: Tuple ``(x, y)`` of the current position.
            goal: Tuple ``(x, y)`` of the destination.
            occupied: Optional collection of positions currently held by
                other riders. Used to pick a corner that does not collide
                with another rider. None means no positions are occupied.

        Returns:
            A list of waypoint tuples.
        """
        start = tuple(start)
        goal = tuple(goal)
        occupied = frozenset(occupied) if occupied is not None else frozenset()
        if start == goal:
            return []
        if PathPlanner.is_direct(start, goal):
            # Special case: target directly above/below/beside the rider.
            return [goal]

        corner_horizontal_first = (goal[0], start[1])
        corner_vertical_first = (start[0], goal[1])

        def corner_score(corner):
            """Rank corners: avoid occupied ones, prefer street corners."""
            return (corner in occupied, not is_street(*corner))

        best_corner = min(
            (corner_horizontal_first, corner_vertical_first),
            key=corner_score,
        )
        return [best_corner, goal]

    @staticmethod
    def nearest_index(origin, points):
        """Return the index of the point nearest to ``origin``.

        Used for multi-destination optimisation: the rider picks up the
        nearest restaurant first.

        Args:
            origin: Tuple ``(x, y)``.
            points: Sequence of tuples ``(x, y)``.

        Returns:
            Index of the nearest point (first one on ties), or 0 if the
            sequence is empty.
        """
        best_index = 0
        best_distance = None
        for index, point in enumerate(points):
            distance = manhattan(origin, point)
            if best_distance is None or distance < best_distance:
                best_distance = distance
                best_index = index
        return best_index
