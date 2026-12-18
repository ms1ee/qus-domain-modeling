"""Grid-based path planning for the 800x800 street map.

The map is divided into 8x8 cells of 100x100 units. Streets lie on the grid
lines (coordinates that are multiples of 100). Riders always travel along
streets: horizontal movement first along the current street, then vertical
movement along the destination's street. Restaurants and customers sit on
street intersections, so every route stays on the road network.
"""
import math

MAP_SIZE = 800
CELL_SIZE = 100


class PathPlanner:
    """Stateless helper providing grid-based route computation."""

    @staticmethod
    def is_street_point(x, y):
        """Return True if the point lies on a street (grid line).

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            True when x or y is aligned with a grid line.
        """
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def distance(a, b):
        """Return the Manhattan distance between two points.

        Along streets the travelled distance equals the Manhattan distance.

        Args:
            a: Tuple (x, y).
            b: Tuple (x, y).

        Returns:
            Integer distance in units.
        """
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def is_directly_aligned(pos, goal):
        """Return True when ``pos`` is directly above or below ``goal``.

        This is the "special case" where the rider must move purely
        vertically to reach the target.

        Args:
            pos: Tuple (x, y) of the current position.
            goal: Tuple (x, y) of the target.

        Returns:
            True if the x coordinates match but the y coordinates differ.
        """
        return pos[0] == goal[0] and pos[1] != goal[1]

    @staticmethod
    def step(x, y, goal_x, goal_y, budget):
        """Advance one position toward a goal by at most ``budget`` units.

        Movement is axis-aligned: the rider first closes the horizontal gap
        along its current street, then the vertical gap along the target's
        street. This prefers streets and produces right-angle turns only.

        Args:
            x: Current X coordinate.
            y: Current Y coordinate.
            goal_x: Target X coordinate.
            goal_y: Target Y coordinate.
            budget: Maximum units that may be travelled this call.

        Returns:
            Tuple (new_x, new_y, used) where ``used`` is the distance moved.
        """
        if budget <= 0:
            return x, y, 0
        if x != goal_x:
            used = min(budget, abs(goal_x - x))
            new_x = x + used if goal_x > x else x - used
            return new_x, y, used
        if y != goal_y:
            used = min(budget, abs(goal_y - y))
            new_y = y + used if goal_y > y else y - used
            return x, new_y, used
        return x, y, 0

    @staticmethod
    def plan(start, goal):
        """Return the list of corner waypoints from ``start`` to ``goal``.

        The route is consistent with :meth:`step`: horizontal first, then
        vertical, turning at the corner (goal_x, start_y).

        Args:
            start: Tuple (x, y) of the start point.
            goal: Tuple (x, y) of the goal point.

        Returns:
            List of (x, y) tuples, starting with ``start``.
        """
        sx, sy = start
        gx, gy = goal
        if (sx, sy) == (gx, gy):
            return [(sx, sy)]
        if sx == gx or sy == gy:
            return [(sx, sy), (gx, gy)]
        return [(sx, sy), (gx, sy), (gx, gy)]

    @staticmethod
    def estimate_ticks(distance, speed):
        """Estimate the number of ticks needed to cover ``distance``.

        Args:
            distance: Total distance in units.
            speed: Speed in units per tick (must be positive).

        Returns:
            Integer number of ticks (ceiling division).
        """
        if distance <= 0 or speed <= 0:
            return 0
        return int(math.ceil(distance / speed))
