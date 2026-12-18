"""Grid-based path planning for riders.

All movement happens along streets. A route between two intersections is an
L-shaped (right-angle) path: first horizontally along the current street, then
vertically along the destination street. Straight routes (same row or column)
are the "directly above or below" special case.
"""

from typing import Iterable, List, Optional, Sequence, Tuple

from grid import GridMap, NODE_STEP, Point

IDLE_STATE = 0


class PathPlanner:
    """Computes street-following routes and per-tick movement steps.

    Attributes:
        grid: The map used for coordinate validation and snapping.
    """

    def __init__(self, grid_map: Optional[GridMap] = None) -> None:
        """Create a planner.

        Args:
            grid_map: Map to plan on; a default 800x800 map is created if omitted.
        """
        self.grid = grid_map or GridMap()

    def anchor(self, point: Sequence[int]) -> Point:
        """Snap a point onto the nearest street intersection."""
        return self.grid.snap_to_intersection(int(point[0]), int(point[1]))

    def find_path(self, start: Sequence[int], goal: Sequence[int]) -> List[Point]:
        """Compute a right-angle street route from ``start`` to ``goal``.

        The route moves horizontally first, then vertically. Every node in the
        result is a street intersection. The start point is not included.

        Args:
            start: Starting point.
            goal: Destination point.

        Returns:
            Ordered list of intersections to visit, ending at ``goal``. Empty
            if the start already equals the goal.
        """
        sx, sy = self.anchor(start)
        gx, gy = self.anchor(goal)
        path: List[Point] = []
        x, y = sx, sy
        step = NODE_STEP if gx > x else -NODE_STEP
        while x != gx:
            x += step
            path.append((x, y))
        step = NODE_STEP if gy > y else -NODE_STEP
        while y != gy:
            y += step
            path.append((x, y))
        return path

    def plan_route(self, start: Sequence[int], stops: Iterable[Sequence[int]]) -> List[Point]:
        """Plan one continuous route through several stops in order.

        Used for the multi-destination case: rider position -> restaurant ->
        customer. Stops are visited in the given order, which keeps the
        pickup-before-delivery constraint.

        Args:
            start: Starting point.
            stops: Ordered destinations.

        Returns:
            Concatenated list of intersections (start excluded).
        """
        route: List[Point] = []
        current = self.anchor(start)
        for stop in stops:
            route.extend(self.find_path(current, stop))
            current = self.anchor(stop)
        return route

    def is_straight(self, start: Sequence[int], goal: Sequence[int]) -> bool:
        """Return True if start and goal share a row or column (special case).

        This covers the rider being directly above or below the target.
        """
        sx, sy = self.anchor(start)
        gx, gy = self.anchor(goal)
        return sx == gx or sy == gy

    @staticmethod
    def path_length(start: Sequence[int], path: Sequence[Point]) -> int:
        """Return the total Manhattan length of a route starting at ``start``."""
        total = 0
        cx, cy = int(start[0]), int(start[1])
        for px, py in path:
            total += abs(px - cx) + abs(py - cy)
            cx, cy = px, py
        return total

    @staticmethod
    def step_towards(x: int, y: int, target: Point, speed: int) -> Tuple[int, int, int]:
        """Move up to ``speed`` units along the street toward an adjacent node.

        Horizontal displacement is resolved before vertical displacement; the
        route only ever changes one axis per segment.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            target: Adjacent intersection to move toward.
            speed: Maximum distance to travel this tick.

        Returns:
            Tuple ``(new_x, new_y, distance_moved)``.
        """
        speed = max(1, int(speed))
        tx, ty = target
        dx = tx - x
        dy = ty - y
        if dx != 0:
            step = min(speed, abs(dx))
            return (x + step if dx > 0 else x - step), y, step
        if dy != 0:
            step = min(speed, abs(dy))
            return x, (y + step if dy > 0 else y - step), step
        return x, y, 0

    @staticmethod
    def should_yield(rider, next_node: Point, riders: Iterable) -> bool:
        """Decide whether ``rider`` should wait before entering ``next_node``.

        Conflict avoidance: if a rider with a lower id that is currently moving
        occupies the next intersection, the higher-id rider yields for a tick.
        The caller caps consecutive yields to prevent deadlock.

        Args:
            rider: The rider that wants to move.
            next_node: The intersection it wants to enter.
            riders: All riders in the system.

        Returns:
            True if the rider should wait this tick.
        """
        for other in riders:
            if other is rider:
                continue
            if (other.x, other.y) == tuple(next_node) and other.state != IDLE_STATE:
                if other.rider_id < rider.rider_id:
                    return True
        return False
