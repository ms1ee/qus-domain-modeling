"""Grid-based path planning for riders on the 800x800 street map.

The map is divided into 8x8 cells of 100x100 units. Streets lie on the grid
lines (coordinates that are multiples of 100). Riders always move monotonically
toward their target, so the route is a shortest Manhattan route. Where several
monotone moves are possible, the planner prefers to keep travelling along a
street. When a rider is directly above or below its target it moves in a
straight line into the target cell.
"""

import logging

logger = logging.getLogger(__name__)

GRID_SIZE = 800
CELL_SIZE = 100
MAX_STEPS = 10000


def _sign(value):
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


class PathPlanner:
    """Pathfinding logic: monotone, street-preferring movement."""

    @staticmethod
    def is_on_street(x, y):
        """Return True if the point lies on a street (grid line)."""
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def next_position(pos, target, speed):
        """Compute the position reached after one tick of movement.

        The rider spends up to ``speed`` units of movement budget. Movement is
        always toward the target along a shortest Manhattan route:
            * Directly above/below or beside the target: straight line.
            * On a horizontal street: keep moving along the street (x axis).
            * On a vertical street: keep moving along the street (y axis).
            * Otherwise: move along the x axis first.

        Args:
            pos: Current (x, y) position.
            target: Target (x, y) position.
            speed: Maximum distance in units for this tick (positive int).

        Returns:
            The new (x, y) tuple.

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        x, y = pos
        tx, ty = target
        budget = speed
        while budget > 0 and (x, y) != (tx, ty):
            if x == tx:
                step = min(budget, abs(ty - y))
                y += _sign(ty - y) * step
            elif y == ty:
                step = min(budget, abs(tx - x))
                x += _sign(tx - x) * step
            elif y % CELL_SIZE == 0:
                step = min(budget, abs(tx - x))
                x += _sign(tx - x) * step
            elif x % CELL_SIZE == 0:
                step = min(budget, abs(ty - y))
                y += _sign(ty - y) * step
            else:
                step = min(budget, abs(tx - x))
                x += _sign(tx - x) * step
            budget -= step
        return (x, y)

    @staticmethod
    def plan_route(start, waypoints, speed):
        """Simulate a route through consecutive waypoints.

        The simulation does not mutate any rider.

        Args:
            start: Starting (x, y) position.
            waypoints: Ordered list of (x, y) destinations.
            speed: Movement speed in units per tick.

        Returns:
            Tuple ``(points, ticks)`` where ``points`` is the list of visited
            positions (including start) and ``ticks`` is the total tick count.

        Raises:
            RuntimeError: If a waypoint cannot be reached within MAX_STEPS.
        """
        pos = tuple(start)
        points = [pos]
        ticks = 0
        for waypoint in waypoints:
            target = tuple(waypoint)
            steps = 0
            while pos != target:
                pos = PathPlanner.next_position(pos, target, speed)
                points.append(pos)
                ticks += 1
                steps += 1
                if steps > MAX_STEPS:
                    raise RuntimeError(f"Route to {target} did not converge")
        logger.debug("Planned route with %d ticks", ticks)
        return points, ticks
