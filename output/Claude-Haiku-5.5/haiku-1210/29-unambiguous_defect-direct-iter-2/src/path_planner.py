"""Grid-based path planning with a street-first preference.

Routes are rectilinear polylines. A route between two points is an L-shaped
path with one corner. The corner is chosen so that the first leg, and if
possible the second leg, run along a street (a grid line). Straight-line
moves (rider directly above/below or beside the target) are handled as a
single segment.
"""

from config import CELL_SIZE
from grid import manhattan


class PathPlanner:
    """Stateless helper providing route planning and movement along routes."""

    @staticmethod
    def choose_corner(start, goal):
        """Pick the corner of the L-shaped route from ``start`` to ``goal``.

        Scoring counts how many legs run along streets for each option. The
        horizontal-first option wins ties.

        Args:
            start: ``(x, y)`` start point.
            goal: ``(x, y)`` destination point.

        Returns:
            The corner point. When start and goal share a row or column the
            goal itself is returned (straight line, special case).
        """
        sx, sy = start
        gx, gy = goal
        if sx == gx or sy == gy:
            # Special case: directly above/below or beside the target.
            return (gx, gy)
        h_score = int(sy % CELL_SIZE == 0) + int(gx % CELL_SIZE == 0)
        v_score = int(sx % CELL_SIZE == 0) + int(gy % CELL_SIZE == 0)
        if h_score >= v_score:
            return (gx, sy)
        return (sx, gy)

    @classmethod
    def plan(cls, start, goal):
        """Plan a rectilinear route from ``start`` to ``goal``.

        Args:
            start: ``(x, y)`` start point.
            goal: ``(x, y)`` destination point.

        Returns:
            List of waypoints beginning with ``start`` and ending with ``goal``.
        """
        start = tuple(start)
        goal = tuple(goal)
        if start == goal:
            return [start]
        corner = cls.choose_corner(start, goal)
        points = [start]
        if corner != start and corner != goal:
            points.append(corner)
        points.append(goal)
        return points

    @staticmethod
    def advance(route, speed):
        """Move along ``route`` by up to ``speed`` units (Manhattan distance).

        Args:
            route: Waypoint list whose first element is the current position.
            speed: Maximum distance covered in one tick.

        Returns:
            Tuple ``(new_position, remaining_route)`` where ``remaining_route``
            starts with ``new_position``.
        """
        if not route:
            return None, []
        points = list(route)
        pos = tuple(points[0])
        budget = max(int(speed), 0)
        while budget > 0 and len(points) > 1:
            nxt = tuple(points[1])
            dx = nxt[0] - pos[0]
            dy = nxt[1] - pos[1]
            dist = abs(dx) + abs(dy)
            if dist <= budget:
                pos = nxt
                budget -= dist
                points.pop(0)
            else:
                # Partial move along the current axis-aligned segment.
                if dx != 0:
                    step = budget if dx > 0 else -budget
                    pos = (pos[0] + step, pos[1])
                else:
                    step = budget if dy > 0 else -budget
                    pos = (pos[0], pos[1] + step)
                budget = 0
                points[0] = pos
        points[0] = pos
        return pos, points

    @classmethod
    def multi_destination_route(cls, start, stops):
        """Build one continuous route visiting ``stops`` in order.

        Args:
            start: Starting ``(x, y)`` point.
            stops: Iterable of ``(x, y)`` destinations, visited in order.

        Returns:
            Concatenated waypoint list without duplicated junction points.
        """
        current = tuple(start)
        route = [current]
        for stop in stops:
            stop = tuple(stop)
            leg = cls.plan(current, stop)
            route.extend(leg[1:])
            current = stop
        return route

    @staticmethod
    def route_length(points):
        """Return the total Manhattan length of a waypoint list."""
        total = 0
        for a, b in zip(points, points[1:]):
            total += manhattan(a, b)
        return total
