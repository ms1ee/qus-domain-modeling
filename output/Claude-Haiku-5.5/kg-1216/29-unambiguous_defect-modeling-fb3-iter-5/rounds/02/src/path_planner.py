"""Grid-based path planning on the 800x800 street map (8x8 cells of 100 units).

Streets are the lines where ``x`` or ``y`` is a multiple of 100.  Restaurants
and customers sit on intersections (both coordinates multiples of 100).  Riders
may stand anywhere on a street, including mid-block.  Routes are built from
axis-aligned segments that only use streets.
"""

import logging

from constants import CELL_SIZE, GRID_SIZE, MAP_SIZE, NODE_STEP

logger = logging.getLogger("dispatch.path")


def snap_to_grid(value):
    """Clamp a single coordinate to ``[0, MAP_SIZE]`` and round to ``NODE_STEP``.

    Args:
        value: Raw coordinate value (any number).

    Returns:
        int: Nearest multiple of ``NODE_STEP`` inside the map.
    """
    clamped = max(0, min(MAP_SIZE, int(value)))
    snapped = ((clamped + NODE_STEP // 2) // NODE_STEP) * NODE_STEP
    return min(MAP_SIZE, snapped)


class PathPlanner:
    """Plans street-constrained routes and single movement steps."""

    def __init__(self, grid_size=GRID_SIZE, cell_size=CELL_SIZE):
        """Create a planner for the given grid geometry.

        Args:
            grid_size: Number of cells per side (default 8).
            cell_size: Side length of one cell in map units (default 100).
        """
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.map_size = grid_size * cell_size

    # ------------------------------------------------------------------
    # Geometry helpers
    # ------------------------------------------------------------------
    @staticmethod
    def in_bounds(x, y):
        """Return True when the point lies inside the map."""
        return 0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE

    @staticmethod
    def is_intersection(x, y):
        """Return True when both coordinates are multiples of ``NODE_STEP``."""
        return PathPlanner.in_bounds(x, y) and x % NODE_STEP == 0 and y % NODE_STEP == 0

    @staticmethod
    def is_road(x, y):
        """Return True when the point lies on a street."""
        return PathPlanner.in_bounds(x, y) and (x % NODE_STEP == 0 or y % NODE_STEP == 0)

    @staticmethod
    def intersections():
        """Return every intersection point of the map as a list of tuples."""
        steps = range(0, MAP_SIZE + 1, NODE_STEP)
        return [(x, y) for x in steps for y in steps]

    @staticmethod
    def mid_block_points():
        """Return road points between intersections (not integer-hundred points).

        Each street has one coordinate on a grid line and the other at a
        cell-centre offset of 50, so these points are roads but never
        restaurant/customer locations.
        """
        steps = range(0, MAP_SIZE + 1, NODE_STEP)
        centres = range(NODE_STEP // 2, MAP_SIZE, NODE_STEP)
        vertical = [(x, y) for x in steps for y in centres]
        horizontal = [(x, y) for y in steps for x in centres]
        return vertical + horizontal

    @staticmethod
    def distance(a, b):
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def grid_cell_of(x, y):
        """Return the ``(column, row)`` index of the grid cell containing a point."""
        col = min(max(x, 0) // CELL_SIZE, GRID_SIZE - 1)
        row = min(max(y, 0) // CELL_SIZE, GRID_SIZE - 1)
        return col, row

    @staticmethod
    def cell_center(x, y):
        """Return the centre point of the cell containing ``(x, y)``.

        Uses ``center_x = (grid_x // 100) * 100 + 50`` as specified.
        """
        col, row = PathPlanner.grid_cell_of(x, y)
        return col * CELL_SIZE + CELL_SIZE // 2, row * CELL_SIZE + CELL_SIZE // 2

    @staticmethod
    def snap_point(point):
        """Return the nearest intersection to ``point``."""
        return snap_to_grid(point[0]), snap_to_grid(point[1])

    @staticmethod
    def _segment_on_street(a, b):
        """Return True when the straight segment ``a``-``b`` lies on one street."""
        if a[1] == b[1]:
            return a[1] % NODE_STEP == 0
        if a[0] == b[0]:
            return a[0] % NODE_STEP == 0
        return False

    @staticmethod
    def _best_exit(start, goal):
        """Return the intersection a mid-block point should drive to first.

        Args:
            start: Road point that is not an intersection.
            goal: Destination intersection.

        Returns:
            tuple[int, int]: The nearer of the two intersections on the same street.
        """
        sx, sy = start
        if sx % NODE_STEP == 0:
            base = sy // NODE_STEP * NODE_STEP
            candidates = [(sx, base), (sx, min(MAP_SIZE, base + NODE_STEP))]
        elif sy % NODE_STEP == 0:
            base = sx // NODE_STEP * NODE_STEP
            candidates = [(base, sy), (min(MAP_SIZE, base + NODE_STEP), sy)]
        else:
            raise ValueError(f"Point {start} is not on a street")
        return min(candidates, key=lambda p: PathPlanner.distance(p, goal))

    # ------------------------------------------------------------------
    # Route planning
    # ------------------------------------------------------------------
    def route(self, start, goal):
        """Compute a street-constrained waypoint list from ``start`` to ``goal``.

        Special cases:
            * Start equals goal: a single-point route.
            * Goal directly above/below/left/right of start: a straight line.
            * Otherwise: a right-angle turn at the intersection that keeps the
              horizontal leg on the start's street row.
            * A start that is mid-block is first driven along its own street to
              the nearer intersection that leads towards the goal.

        Args:
            start: ``(x, y)`` start point (must be on a street).
            goal: ``(x, y)`` destination point (snapped to an intersection).

        Returns:
            list[tuple[int, int]]: Ordered waypoints including start and goal.
        """
        start = (int(start[0]), int(start[1]))
        goal = self.snap_point((int(goal[0]), int(goal[1])))
        if start == goal:
            return [start]
        if self.is_intersection(*start):
            return self._route_between_intersections(start, goal)
        if not self.is_road(*start):
            raise ValueError(f"Start point {start} is not on a road")
        entry = self._best_exit(start, goal)
        return [start] + self._route_between_intersections(entry, goal)

    def _route_between_intersections(self, start, goal):
        """Route between two intersections using at most one right-angle turn."""
        if start == goal:
            return [start]
        bx, by = start
        gx, gy = goal
        if bx == gx or by == gy:
            core = [start, goal]
        else:
            core = [start, (gx, by), goal]
        for a, b in zip(core, core[1:]):
            if not self._segment_on_street(a, b):
                raise ValueError(f"No street route between {a} and {b}")
        return core

    @staticmethod
    def path_length(waypoints):
        """Return the total Manhattan length of a waypoint list."""
        return float(sum(PathPlanner.distance(a, b) for a, b in zip(waypoints, waypoints[1:])))

    def optimize_stop_order(self, start, stops):
        """Order multiple destinations with a greedy nearest-neighbour heuristic.

        Args:
            start: Starting point.
            stops: Iterable of destination points.

        Returns:
            list[tuple[int, int]]: Stops in a visiting order.
        """
        remaining = list(stops)
        ordered = []
        current = start
        while remaining:
            nxt = min(remaining, key=lambda p: self.distance(current, p))
            ordered.append(nxt)
            remaining.remove(nxt)
            current = nxt
        return ordered

    def plan_multi_stop(self, start, stops):
        """Build one continuous route visiting all ``stops`` in optimised order.

        Args:
            start: Starting point.
            stops: Iterable of destination points.

        Returns:
            list[tuple[int, int]]: Combined waypoint list.
        """
        waypoints = [(int(start[0]), int(start[1]))]
        current = waypoints[0]
        for stop in self.optimize_stop_order(current, stops):
            leg = self.route(current, stop)
            waypoints.extend(leg[1:])
            current = stop
        return waypoints

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    @staticmethod
    def step_towards(x, y, tx, ty, speed):
        """Advance a position by up to ``speed`` units towards an axis-aligned target.

        Horizontal movement is applied first, then vertical.  For a target
        directly above/below or left/right only one axis changes, which gives
        the straight-line "special case" movement.

        Args:
            x, y: Current position.
            tx, ty: Target position (should share a row or column with ``x, y``).
            speed: Maximum units to move this tick.

        Returns:
            tuple[int, int, int]: New ``x``, new ``y`` and distance moved.
        """
        budget = max(0, int(speed))
        moved = 0
        if x != tx and budget > 0:
            step = min(abs(tx - x), budget)
            x += step if tx > x else -step
            budget -= step
            moved += step
        if y != ty and budget > 0:
            step = min(abs(ty - y), budget)
            y += step if ty > y else -step
            budget -= step
            moved += step
        return x, y, moved
