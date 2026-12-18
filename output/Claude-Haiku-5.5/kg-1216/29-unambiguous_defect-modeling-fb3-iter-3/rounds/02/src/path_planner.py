"""Grid-based path planning for riders.

All movement happens along streets. A route between two intersections is an
L-shaped (right-angle) path: first horizontally along the current street, then
vertically along the destination street. Straight routes (same row or column)
are the "directly above or below" special case. A rider that starts on a
mid-block road point first drives to the nearest adjacent intersection.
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
        """Compute a right-angle street route between two intersections.

        The route moves horizontally first, then vertically. The start point
        is not included; the goal is included.

        Args:
            start: Starting intersection.
            goal: Destination point (snapped to an intersection).

        Returns:
            Ordered list of intersections to visit. Empty if start equals goal.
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

    def street_entries(self, point: Sequence[int]) -> List[Point]:
        """Return the intersections adjacent to a mid-block road point.

        Args:
            point: A road point that is not an intersection.

        Returns:
            The one or two intersections at the ends of the street segment.
        """
        x, y = int(point[0]), int(point[1])
        lo_x = (x // NODE_STEP) * NODE_STEP
        hi_x = lo_x + NODE_STEP
        lo_y = (y // NODE_STEP) * NODE_STEP
        hi_y = lo_y + NODE_STEP
        if y % NODE_STEP == 0:
            candidates = [(lo_x, y), (hi_x, y)]
        else:
            candidates = [(x, lo_y), (x, hi_y)]
        return [c for c in candidates if self.grid.is_intersection(c[0], c[1])]

    def plan_route(self, start: Sequence[int], stops: Iterable[Sequence[int]]) -> List[Point]:
        """Plan one continuous route through several stops in order.

        Used for the multi-destination case: rider position -> restaurant ->
        customer. If the rider is on a mid-block road point, the route begins
        with the adjacent intersection nearest to the first stop.

        Args:
            start: Starting point (intersection or mid-block road point).
            stops: Ordered destinations.

        Returns:
            Concatenated list of points to visit (start excluded).
        """
        stops = [self.anchor(s) for s in stops]
        route: List[Point] = []
        current = (int(start[0]), int(start[1]))
        if not stops:
            return route
        if not self.grid.is_intersection(current[0], current[1]):
            entries = self.street_entries(current)
            if not entries:
                raise ValueError(f"Point {current} is not on a street.")
            target = stops[0]
            entry = min(entries, key=lambda p: abs(p[0] - target[0]) + abs(p[1] - target[1]))
            route.append(entry)
            current = entry
        for stop in stops:
            route.extend(self.find_path(current, stop))
            current = stop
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
            target: Adjacent point to move toward.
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
        occupies the next point, the higher-id rider yields for a tick. The
        caller caps consecutive yields to prevent deadlock.

        Args:
            rider: The rider that wants to move.
            next_node: The point it wants to enter.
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
