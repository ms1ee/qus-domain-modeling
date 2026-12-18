"""Grid-based path planning for riders.

Routes are Manhattan (axis-aligned) polylines. When two Manhattan routes are
possible, the planner prefers the one whose segments travel along streets
(grid lines at multiples of 100). Riders that are directly above or below their
target use a straight-line special case.
"""

from grid import CELL_SIZE

Point = tuple


class PathPlanner:
    """Computes axis-aligned routes between map points."""

    def plan(self, start: Point, goal: Point) -> list:
        """Plan a route from ``start`` to ``goal``.

        Args:
            start: Current ``(x, y)`` position.
            goal: Destination ``(x, y)`` position.

        Returns:
            A list of waypoints ending at ``goal``. Consecutive waypoints share
            either the x or the y coordinate. An empty list means the rider is
            already at the goal.
        """
        sx, sy = start
        gx, gy = goal
        if (sx, sy) == (gx, gy):
            return []
        # Directly above/below (or left/right) of the target: straight line.
        if sx == gx or sy == gy:
            return [(gx, gy)]

        # Horizontal-first corner is (gx, sy); vertical-first corner is (sx, gy).
        score_h_first = (
            (abs(gx - sx) if sy % CELL_SIZE == 0 else 0)
            + (abs(gy - sy) if gx % CELL_SIZE == 0 else 0)
        )
        score_v_first = (
            (abs(gy - sy) if sx % CELL_SIZE == 0 else 0)
            + (abs(gx - sx) if gy % CELL_SIZE == 0 else 0)
        )
        corner = (gx, sy) if score_h_first >= score_v_first else (sx, gy)
        return [corner, (gx, gy)]

    def plan_multi(self, start: Point, stops: list) -> list:
        """Plan a continuous route visiting several stops in order."""
        waypoints: list = []
        current = start
        for stop in stops:
            waypoints.extend(self.plan(current, stop))
            current = stop
        return waypoints

    @staticmethod
    def is_directly_above_or_below(start: Point, goal: Point) -> bool:
        """Return True if ``start`` and ``goal`` share an x coordinate."""
        return start[0] == goal[0] and start[1] != goal[1]

    @staticmethod
    def next_step(current: Point, waypoint: Point) -> Point:
        """Return the unit step from ``current`` toward ``waypoint``.

        Movement is along x first, then along y. If already at the waypoint,
        ``current`` is returned.
        """
        cx, cy = current
        wx, wy = waypoint
        if cx != wx:
            return (cx + (1 if wx > cx else -1), cy)
        if cy != wy:
            return (cx, cy + (1 if wy > cy else -1))
        return (cx, cy)
