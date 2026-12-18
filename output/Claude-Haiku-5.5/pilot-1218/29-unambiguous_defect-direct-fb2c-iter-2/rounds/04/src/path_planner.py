"""Grid-based path planning for the 800x800 delivery map.

The map is an 8x8 grid of 100x100 cells. Streets lie on the grid lines,
i.e. every point whose x or y coordinate is a multiple of 100 is a road.
Intersections (both coordinates multiples of 100) form a 9x9 graph that
is used for breadth-first route search. Restaurant and customer locations
are cell centers (50, 150, ...) and are connected to the street network
through the nearest corner intersection(s) of their cell.
"""

from collections import deque
from typing import Deque, Dict, List, Optional, Sequence, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = 8
NODE_COUNT = GRID_SIZE + 1  # 9 intersections per axis
NEIGHBOR_STEPS: Tuple[Point, ...] = (
    (CELL_SIZE, 0),
    (-CELL_SIZE, 0),
    (0, CELL_SIZE),
    (0, -CELL_SIZE),
)


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points.

    Args:
        a: First point as ``(x, y)``.
        b: Second point as ``(x, y)``.

    Returns:
        ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def is_on_road(point: Point) -> bool:
    """Return True if ``point`` lies on a street (grid line).

    Args:
        point: Point as ``(x, y)``.
    """
    return point[0] % CELL_SIZE == 0 or point[1] % CELL_SIZE == 0


def is_intersection(point: Point) -> bool:
    """Return True if ``point`` is a street intersection.

    Args:
        point: Point as ``(x, y)``.
    """
    return point[0] % CELL_SIZE == 0 and point[1] % CELL_SIZE == 0


class PathPlanner:
    """Plan axis-aligned routes along the street grid.

    Routes always prefer streets: they travel between intersections along
    grid lines and only leave the street network for the final (or first)
    short leg into a restaurant/customer cell center.
    """

    def candidate_nodes(self, point: Point) -> List[Point]:
        """Return the intersections a point can enter the street network from.

        * Intersections map to themselves.
        * Points on a street map to the two intersections of that street
          segment.
        * Off-street points (cell centers) map to the four corners of
          their cell.

        Args:
            point: Point as ``(x, y)``.

        Returns:
            A list of intersection coordinates.
        """
        x, y = point
        if x % CELL_SIZE == 0 and y % CELL_SIZE == 0:
            return [(x, y)]
        if x % CELL_SIZE == 0:
            xs = [x]
        else:
            base = (x // CELL_SIZE) * CELL_SIZE
            xs = [base, base + CELL_SIZE]
        if y % CELL_SIZE == 0:
            ys = [y]
        else:
            base = (y // CELL_SIZE) * CELL_SIZE
            ys = [base, base + CELL_SIZE]
        return [(a, b) for a in xs for b in ys]

    def bfs_path(self, src: Point, dst: Point) -> List[Point]:
        """Return the shortest hop path between two intersections.

        Args:
            src: Source intersection.
            dst: Destination intersection.

        Returns:
            List of intersections from ``src`` to ``dst`` inclusive, or an
            empty list if no path exists.
        """
        if src == dst:
            return [src]
        parent: Dict[Point, Optional[Point]] = {src: None}
        queue: Deque[Point] = deque([src])
        while queue:
            node = queue.popleft()
            for dx, dy in NEIGHBOR_STEPS:
                nxt = (node[0] + dx, node[1] + dy)
                if not (0 <= nxt[0] <= MAP_SIZE and 0 <= nxt[1] <= MAP_SIZE):
                    continue
                if nxt in parent:
                    continue
                parent[nxt] = node
                if nxt == dst:
                    path: List[Point] = []
                    cur: Optional[Point] = dst
                    while cur is not None:
                        path.append(cur)
                        cur = parent[cur]
                    path.reverse()
                    return path
                queue.append(nxt)
        return []

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Plan waypoints from ``start`` to ``goal``.

        The planner evaluates every combination of entry intersection near
        the start and exit intersection near the goal, and keeps the
        cheapest combination. The returned list excludes ``start`` and ends
        with ``goal``.

        Args:
            start: Current position ``(x, y)``.
            goal: Target position ``(x, y)``.

        Returns:
            Ordered waypoints. An empty list means ``start == goal``.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []

        best_cost: Optional[int] = None
        best_entry: Optional[Point] = None
        best_nodes: List[Point] = []
        for entry in self.candidate_nodes(start):
            for exit_node in self.candidate_nodes(goal):
                nodes = self.bfs_path(entry, exit_node)
                if not nodes:
                    continue
                hops = len(nodes) - 1
                cost = (
                    manhattan(start, entry)
                    + hops * CELL_SIZE
                    + manhattan(exit_node, goal)
                )
                if best_cost is None or cost < best_cost:
                    best_cost = cost
                    best_entry = entry
                    best_nodes = nodes

        if best_entry is None:
            # Unreachable in a full grid; fall back to a direct move.
            return [goal]

        if start != best_entry:
            waypoints = list(best_nodes)
        else:
            waypoints = best_nodes[1:]
        if not waypoints or waypoints[-1] != goal:
            waypoints.append(goal)
        return waypoints

    @staticmethod
    def step_along(
        position: Point, waypoints: Sequence[Point], budget: int
    ) -> Tuple[Point, List[Point]]:
        """Advance along ``waypoints`` by at most ``budget`` units.

        Movement is axis-aligned: horizontal movement is preferred when the
        target differs in x, otherwise the rider moves vertically. This
        naturally handles targets directly above or below the rider.

        Args:
            position: Current ``(x, y)``.
            waypoints: Remaining waypoints (the first is the next target).
            budget: Distance the rider can travel this tick.

        Returns:
            Tuple of the new position and the remaining waypoints.
        """
        x, y = position
        remaining = list(waypoints)
        while budget > 0 and remaining:
            tx, ty = remaining[0]
            dx, dy = tx - x, ty - y
            if dx == 0 and dy == 0:
                remaining.pop(0)
                continue
            if dx != 0:
                step = min(budget, abs(dx))
                x += step if dx > 0 else -step
            else:
                step = min(budget, abs(dy))
                y += step if dy > 0 else -step
            budget -= step
            if (x, y) == (tx, ty):
                remaining.pop(0)
        return (x, y), remaining
