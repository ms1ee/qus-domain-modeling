"""Grid-based path planning for riders.

Riders move one unit at a time. Movement prefers streets: a rider on a
horizontal street moves horizontally, a rider on a vertical street moves
vertically, and right-angle turns happen only at intersections. Targets are
always street intersections, so every step stays on a road.
"""

from geo import CELL_SIZE, GridMap, snap_to_intersection


class PathPlanner:
    """Computes single steps, budgeted movement and complete routes."""

    algorithm = "street-first grid walk"
    MAX_ROUTE_STEPS = 20000

    def __init__(self, grid_map=None):
        """Create a planner bound to a grid map.

        Args:
            grid_map: Optional :class:`geo.GridMap`; a default map is used if omitted.
        """
        self.grid_map = grid_map if grid_map is not None else GridMap()

    @staticmethod
    def next_step(x, y, tx, ty):
        """Return the position one unit closer to ``(tx, ty)`` along the streets.

        Rules, in priority order:
            1. On a horizontal street and not yet in the target column: move in x.
            2. On a vertical street and not yet in the target row: move in y.
            3. Off-road (neither coordinate on a grid line): move in y toward
               the nearest street so the rider re-enters the road network.
        """
        if x == tx and y == ty:
            return x, y
        if y % CELL_SIZE == 0 and x != tx:
            return (x + 1 if tx > x else x - 1), y
        if x % CELL_SIZE == 0 and y != ty:
            return x, (y + 1 if ty > y else y - 1)
        target_y = snap_to_intersection(y)
        if target_y == y:
            target_y = ty
        return x, (y + 1 if target_y > y else y - 1)

    @staticmethod
    def is_aligned(x, y, tx, ty):
        """Return True when the rider is directly above or below/left or right of the target.

        This is the special case used to set ``Rider.special_case``.
        """
        return (x == tx) != (y == ty)

    @classmethod
    def advance(cls, x, y, tx, ty, budget, is_blocked=None):
        """Move towards ``(tx, ty)`` spending at most ``budget`` unit steps.

        Args:
            x, y: Current position.
            tx, ty: Target position.
            budget: Maximum number of unit steps to take.
            is_blocked: Optional callable ``(nx, ny) -> bool``. If it returns
                True for the next cell, movement stops (conflict avoidance).

        Returns:
            Tuple ``(x, y, remaining_budget, blocked)``.
        """
        blocked = False
        while budget > 0 and (x, y) != (tx, ty):
            nx, ny = cls.next_step(x, y, tx, ty)
            if is_blocked is not None and is_blocked(nx, ny):
                blocked = True
                break
            x, y = nx, ny
            budget -= 1
        return x, y, budget, blocked

    @classmethod
    def plan_route(cls, x, y, waypoints):
        """Compute the full unit-step route from ``(x, y)`` through ``waypoints``.

        Waypoints are visited in the given order (e.g. restaurant then customer).

        Returns:
            List of ``(x, y)`` points, starting with the origin.

        Raises:
            RuntimeError: If the route exceeds ``MAX_ROUTE_STEPS``.
        """
        route = [(x, y)]
        current = (x, y)
        steps = 0
        for tx, ty in waypoints:
            while current != (tx, ty):
                if steps >= cls.MAX_ROUTE_STEPS:
                    raise RuntimeError("Route planning exceeded the step limit.")
                current = cls.next_step(current[0], current[1], tx, ty)
                route.append(current)
                steps += 1
        return route
