"""Grid-based path planning for riders.

Routes are built from axis-aligned segments only, so every rider moves
horizontally or vertically along the grid. When two possible single-corner
routes exist, the one whose segments run along streets (grid lines) is chosen.
Riders move independently and never block each other, which means the planner
cannot create waiting cycles; this is how deadlocks are avoided.
"""

from config import CELL_SIZE


class PathPlanner:
    """Stateless helper that produces waypoint lists for riders."""

    @staticmethod
    def is_special_case(start, goal) -> bool:
        """Return True when the rider is directly above/below or left/right of the target.

        Such targets are reached by a single straight-line movement.

        Args:
            start: Current position ``(x, y)``.
            goal: Target position ``(x, y)``.

        Returns:
            bool: True when the two points share an x or y coordinate.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    @staticmethod
    def plan(start, goal) -> list:
        """Plan an axis-aligned waypoint route from ``start`` to ``goal``.

        Args:
            start: Current position ``(x, y)``.
            goal: Destination ``(x, y)``.

        Returns:
            list: Ordered waypoints ending with ``goal``. Empty when already there.
        """
        sx, sy = start
        gx, gy = goal
        if (sx, sy) == (gx, gy):
            return []
        if sx == gx or sy == gy:
            return [(gx, gy)]

        horizontal_corner = (gx, sy)   # move along y first, then along x
        vertical_corner = (sx, gy)     # move along x first, then along y

        # Score each option by how many of its two segments lie on streets.
        h_score = int(sy % CELL_SIZE == 0) + int(gx % CELL_SIZE == 0)
        v_score = int(sx % CELL_SIZE == 0) + int(gy % CELL_SIZE == 0)
        corner = vertical_corner if v_score > h_score else horizontal_corner
        return [corner, (gx, gy)]
