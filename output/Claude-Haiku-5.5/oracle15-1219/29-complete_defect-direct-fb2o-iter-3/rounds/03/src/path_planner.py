"""Grid-based path planning with a preference for street travel.

Streets are the grid lines where an x or y coordinate is a multiple of the
cell size. Cell centers (where riders, restaurants and customers sit) are
never on streets, so routes are built from axis-aligned segments and the
planner prefers routes whose segments run along streets.
"""

from config import SETTINGS


class PathPlanner:
    """Stateless pathfinding helpers for the 800x800 grid map."""

    @classmethod
    def is_street(cls, value):
        """Return True when a coordinate lies on a street grid line.

        Args:
            value: Coordinate component (x or y).

        Returns:
            bool: True if ``value`` is a multiple of the cell size.
        """
        return value % SETTINGS["cell_size"] == 0

    @classmethod
    def nearest_street(cls, value):
        """Return the nearest street line to a coordinate, clamped to the map.

        Args:
            value: Coordinate component (x or y).

        Returns:
            int: Street coordinate in the range 0..map_size.
        """
        cell = SETTINGS["cell_size"]
        street = (value + cell // 2) // cell * cell
        return min(max(street, 0), SETTINGS["map_size"])

    @classmethod
    def plan(cls, start, goal):
        """Compute axis-aligned waypoints from start to goal.

        Special case: when start and goal share an x or y coordinate (the goal
        is directly above/below or left/right of the start) a straight move is
        returned. Otherwise the candidates are two right-angle L-shaped routes
        and two street-detour routes; the candidate with the greatest length
        travelled along streets is chosen, ties broken by total length.

        Args:
            start: (x, y) starting position.
            goal: (x, y) destination.

        Returns:
            list[tuple]: Waypoints ending at ``goal`` (empty if already there).
        """
        sx, sy = start
        gx, gy = goal
        if (sx, sy) == (gx, gy):
            return []
        if sx == gx or sy == gy:
            return [(gx, gy)]

        ys = cls.nearest_street(sy)
        xs = cls.nearest_street(sx)
        candidates = [
            [(gx, sy), (gx, gy)],                 # horizontal first
            [(sx, gy), (gx, gy)],                 # vertical first
            [(sx, ys), (gx, ys), (gx, gy)],       # detour onto horizontal street
            [(xs, sy), (xs, gy), (gx, gy)],       # detour onto vertical street
        ]

        best = None
        best_key = None
        for candidate in candidates:
            points = cls._dedupe(start, candidate)
            key = (
                -cls.street_length(start, points),
                cls.total_length(start, points),
            )
            if best_key is None or key < best_key:
                best, best_key = points, key
        return best

    @classmethod
    def plan_route(cls, start, goals):
        """Plan a continuous route visiting several destinations in order.

        Args:
            start: (x, y) starting position.
            goals: Sequence of (x, y) destinations.

        Returns:
            list[tuple]: Concatenated waypoints for every leg of the route.
        """
        route = []
        current = tuple(start)
        for goal in goals:
            leg = cls.plan(current, goal)
            route.extend(leg)
            current = tuple(goal)
        return route

    @classmethod
    def street_length(cls, start, points):
        """Sum the length of segments that run along a street.

        Args:
            start: Starting (x, y) position.
            points: Waypoints following ``start``.

        Returns:
            int: Length of street-aligned travel.
        """
        total = 0
        prev = tuple(start)
        for point in points:
            if point[1] == prev[1] and cls.is_street(point[1]):
                total += abs(point[0] - prev[0])
            elif point[0] == prev[0] and cls.is_street(point[0]):
                total += abs(point[1] - prev[1])
            prev = point
        return total

    @classmethod
    def total_length(cls, start, points):
        """Sum the Manhattan length of all segments.

        Args:
            start: Starting (x, y) position.
            points: Waypoints following ``start``.

        Returns:
            int: Total travelled distance.
        """
        total = 0
        prev = tuple(start)
        for point in points:
            total += abs(point[0] - prev[0]) + abs(point[1] - prev[1])
            prev = point
        return total

    @staticmethod
    def _dedupe(start, points):
        """Remove consecutive duplicate waypoints.

        Args:
            start: Starting (x, y) position.
            points: Candidate waypoints.

        Returns:
            list[tuple]: Waypoints without repeated consecutive positions.
        """
        result = []
        prev = tuple(start)
        for point in points:
            point = tuple(point)
            if point != prev:
                result.append(point)
                prev = point
        return result

    @staticmethod
    def is_blocked(point, riders, exclude=None):
        """Check whether another rider already occupies a point.

        Args:
            point: (x, y) position to test.
            riders: Iterable of Rider objects.
            exclude: Rider to ignore (usually the moving rider).

        Returns:
            bool: True when another rider stands on ``point``.
        """
        for other in riders:
            if other is exclude:
                continue
            if (other.x, other.y) == tuple(point):
                return True
        return False
