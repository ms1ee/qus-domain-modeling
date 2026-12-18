"""Grid-based path planning on the 800x800 street map (8x8 cells of 100 units).

Streets are the lines where ``x`` or ``y`` is a multiple of 100.  Restaurants
and customers sit on intersections (both coordinates multiples of 100).  Riders
may stand at cell centres or anywhere on a street; they first connect to the
street network and then follow axis-aligned segments.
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
    def cell_centres():
        """Return the centre point of every grid cell (``(i*100+50, j*100+50)``)."""
        return [(col * CELL_SIZE + CELL_SIZE // 2, row * CELL_SIZE + CELL_SIZE // 2)
                for col in range(GRID_SIZE) for row in range(GRID_SIZE)]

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
        """Return the intersection a street point should drive to first.

        Args:
            start: Point on a street that is not an intersection.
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

    @staticmethod
    def _best_street_access(start, goal):
        """Return the street point a cell-interior point should drive to first.

        The rider moves horizontally to the nearer vertical street (x multiple
        of 100) that leads towards the goal.
        """
        sx, sy = start
        low = sx // NODE_STEP * NODE_STEP
        high = min(MAP_SIZE, low + NODE_STEP)
        candidates = [(low, sy), (high, sy)]
        return min(candidates, key=lambda p: PathPlanner.distance(p, goal))

    # ------------------------------------------------------------------
    # Route planning
    # ------------------------------------------------------------------
    def route(self, start, goal):
        """Compute a street-constrained waypoint list from ``start`` to ``goal``.

        Special cases:
            * Start equals goal: a single-point route.
            * Goal directly above/below/left/right of start: a straight line
            * Start on an intersection: at most one right-angle turn.
            * Start on a street mid-block: drive to the nearer intersection
              leading towards the goal first.
            * Start at a cell centre (off-street): connect horizontally to the
              nearest street first.

        Args:
            start: ``(x, y)`` start point.
            goal: ``(x, y)`` destination point (snapped to an intersection).

        Returns:
            list[tuple[int, int]]: Ordered waypoints including start and goal.
        """
        start = (int(start[0]), int(start[1]))
        goal = self.snap_point((int(goal[0]), int(goal[1])))
        if start == goal:
            return [start]
        sx, sy = start
        gx, gy = goal
        if self.is_intersection(sx, sy):
            return self._route_between_intersections(start, goal)
        if sx == gx or sy == gy:
            # Directly above/below or left/right: straight line along a street.
            return [start, goal]
        if sx % NODE_STEP == 0 or sy % NODE_STEP == 0:
            entry = self._best_exit(start, goal)
            return [start] + self._route_between_intersections(entry, goal)
        # Cell-interior point: connect to the nearest street, then continue.
        access = self._best_street_access(start, goal)
        return [start] + self.route(access, goal)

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
            tx, ty: Target position.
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
