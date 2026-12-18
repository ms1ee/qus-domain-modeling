"""Grid-based path planning for riders.

The map is a street grid. Grid lines are at multiples of 100 units. A point is
on a street when its x or y coordinate lies on a grid line. Riders move only
along streets, with horizontal-then-vertical right-angle turns. Targets
(restaurants and customers) are always grid intersections.

Conflict handling: riders do not physically block one another, so two riders
can share a street without waiting for each other. Because no rider ever waits
on another, circular waits (deadlocks) cannot occur.
"""

import math

import config

GRID = config.GRID_CELL_SIZE


class PathPlanner:
    """Stateless helper providing pathfinding and movement rules."""

    @staticmethod
    def is_on_street(x, y):
        """Return True if the point lies on a grid street line."""
        return x % GRID == 0 or y % GRID == 0

    @staticmethod
    def is_intersection(x, y):
        """Return True if the point is a grid intersection."""
        return x % GRID == 0 and y % GRID == 0

    @staticmethod
    def nearest_intersection(x, y):
        """Snap a point to the nearest grid intersection inside the map.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            Tuple (x, y) of the nearest intersection.
        """
        def snap(value):
            snapped = int(round(value / GRID)) * GRID
            return min(max(snapped, config.COORD_MIN), config.MAP_SIZE)

        return snap(x), snap(y)

    @staticmethod
    def is_directly_above_or_below(x, y, tx, ty):
        """Return True when the rider shares the target column but not the row.

        This is the special case where the rider moves purely vertically
        toward its target.
        """
        return x == tx and y != ty

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two (x, y) points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def advance(x, y, tx, ty, budget):
        """Move one step toward (tx, ty) along streets using at most ``budget``.

        Movement rules:
            1. If on a horizontal street and not in the target column, move
               horizontally.
            2. If in the target column, move vertically (special case: directly
               above or below the target).
            3. If off-street (should not normally happen), snap toward the
               nearest horizontal street first.

        Args:
            x: Current X.
            y: Current Y.
            tx: Target X.
            ty: Target Y.
            budget: Maximum units that can be travelled this step.

        Returns:
            Tuple (new_x, new_y, used) where ``used`` is the distance covered.
        """
        if (x, y) == (tx, ty) or budget <= 0:
            return x, y, 0

        if x != tx and y % GRID == 0:
            step = min(budget, abs(tx - x))
            new_x = x + step if tx > x else x - step
            return new_x, y, step

        if x == tx:
            step = min(budget, abs(ty - y))
            new_y = y + step if ty > y else y - step
            return x, new_y, step

        # Off-street fallback: move vertically to the nearest horizontal street.
        remainder = y % GRID
        line_y = y - remainder if remainder < GRID / 2 else y + (GRID - remainder)
        step = min(budget, abs(line_y - y))
        if step == 0:
            return x, y, 0
        new_y = y + step if line_y > y else y - step
        return x, new_y, step

    @classmethod
    def plan_route(cls, start, waypoints):
        """Build a street route through the given waypoints.

        The route starts at the intersection nearest to ``start`` and visits
        each waypoint in order using horizontal-then-vertical segments. The
        result contains only intersections (corner points included).

        Args:
            start: (x, y) starting position.
            waypoints: Ordered list of (x, y) grid intersections.

        Returns:
            List of (x, y) route nodes.
        """
        current = cls.nearest_intersection(*start)
        nodes = [current]
        for waypoint in waypoints:
            target = (int(waypoint[0]), int(waypoint[1]))
            corner = (target[0], current[1])
            for node in (corner, target):
                if node != nodes[-1]:
                    nodes.append(node)
            current = target
        return nodes

    @staticmethod
    def route_length(nodes):
        """Return the total Manhattan length of a route."""
        return sum(
            PathPlanner.manhattan(a, b) for a, b in zip(nodes, nodes[1:])
        )

    @staticmethod
    def estimate_ticks(distance, speed):
        """Return the number of ticks needed to travel ``distance`` at ``speed``."""
        if speed <= 0:
            return 0
        return math.ceil(distance / speed)
