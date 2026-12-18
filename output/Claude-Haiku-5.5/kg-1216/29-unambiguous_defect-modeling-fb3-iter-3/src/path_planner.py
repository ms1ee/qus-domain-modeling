"""Grid-based path planning for riders.

Restaurants and customers sit at street intersections (both coordinates are
multiples of 100). Every other point is a road position. Routes are L-shaped:
horizontal first, then vertical, which gives right-angle turns and straight
segments. A rider that starts away from an intersection first moves to the
intersection that is cheapest to reach toward its first stop.
"""

from typing import Iterable, List, Optional, Sequence, Tuple

from grid import GridMap, NODE_STEP, Point

IDLE_STATE = 0


class PathPlanner:
    """Computes routes and per-tick movement steps on the grid.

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
        """Compute a right-angle route between two intersections.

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

    def _prefix_options(self, point: Sequence[int]) -> List[List[Point]]:
        """Return the short moves that bring a non-intersection point onto an intersection.

        Points on a street need at most one move. Points in the interior of a
        block move horizontally to a neighbouring street column, then vertically
        to one of the two surrounding intersections.

        Args:
            point: Current position (not an intersection).

        Returns:
            List of candidate move sequences; each ends on an intersection.
        """
        x, y = int(point[0]), int(point[1])
        g = NODE_STEP
        lo_x = (x // g) * g
        hi_x = lo_x + g
        lo_y = (y // g) * g
        hi_y = lo_y + g
        options: List[List[Point]] = []
        if y % g == 0:
            options.append([(lo_x, y)])
            options.append([(hi_x, y)])
        elif x % g == 0:
            options.append([(x, lo_y)])
            options.append([(x, hi_y)])
        else:
            for cx in (lo_x, hi_x):
                for cy in (lo_y, hi_y):
                    options.append([(cx, y), (cx, cy)])
        return [o for o in options if self.grid.is_intersection(o[-1][0], o[-1][1])]

    def plan_route(self, start: Sequence[int], stops: Iterable[Sequence[int]]) -> List[Point]:
        """Plan one continuous route through several stops in order.

        Used for the multi-destination case: rider position -> restaurant ->
        customer. If the rider is not on an intersection, the route begins with
        the cheapest short move onto an intersection toward the first stop.

        Args:
            start: Starting point (any road position).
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
            best: Optional[List[Point]] = None
            best_cost = None
            target = stops[0]
            for option in self._prefix_options(current):
                end = option[-1]
                cost = self.path_length(current, option) + abs(end[0] - target[0]) + abs(
                    end[1] - target[1]
                )
                if best_cost is None or cost < best_cost:
                    best = option
                    best_cost = cost
            if best is None:
                raise ValueError(f"Point {current} cannot reach a street intersection.")
            route.extend(best)
            current = best[-1]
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
        """Move up to ``speed`` units toward an adjacent point along one axis.

        Horizontal displacement is resolved before vertical displacement; each
        route segment changes only one axis.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            target: Point to move toward.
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
