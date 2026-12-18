"""Grid-based path planning on the street network.

The map is an 800x800 area divided into 8x8 cells of 100x100 units.

* Points whose coordinates are both multiples of 100 are street
  intersections (location nodes on the grid lines).
* The centre of each cell (``x % 100 == 50`` and ``y % 100 == 50``) is the
  point used for restaurants, customers and rider start positions. A cell
  centre is reached from the streets through one of its four corner
  intersections, via the midpoint of the cell edge that lies on the street.
* Streets are the axis-aligned lines between neighbouring intersections, so
  every movement is either horizontal or vertical. A point that is not on a
  street first moves to the nearest street point.
"""

import heapq
import itertools
import logging
import math

import config

logger = logging.getLogger("dispatch")

DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def is_within_map(x, y):
    """Return True if the point lies inside the map bounds (inclusive)."""
    return config.COORD_MIN <= x <= config.MAP_SIZE and \
        config.COORD_MIN <= y <= config.MAP_SIZE


def is_intersection(x, y):
    """Return True if the point is a street intersection (both coordinates
    are multiples of the cell size and inside the map)."""
    step = config.CELL_SIZE
    return is_within_map(x, y) and x % step == 0 and y % step == 0


def is_cell_center(x, y):
    """Return True if the point is the centre of a grid cell."""
    half = config.CELL_SIZE // 2
    return (is_within_map(x, y) and x % config.CELL_SIZE == half
            and y % config.CELL_SIZE == half)


def is_on_road(x, y):
    """Return True if the point lies on a street (either coordinate is a
    multiple of the cell size) and inside the map."""
    step = config.CELL_SIZE
    return is_within_map(x, y) and (x % step == 0 or y % step == 0)


def all_intersections():
    """Return every street intersection of the map as (x, y) tuples."""
    step = config.CELL_SIZE
    count = config.GRID_CELLS + 1
    return [(i * step, j * step) for i in range(count) for j in range(count)]


def cell_centers():
    """Return the centre point of every grid cell as (x, y) tuples."""
    step = config.CELL_SIZE
    half = step // 2
    return [(i * step + half, j * step + half)
            for i in range(config.GRID_CELLS)
            for j in range(config.GRID_CELLS)]


def to_cell_center(x, y):
    """Convert raw coordinates to the centre of the containing grid cell.

    Each coordinate is clamped to 0-800; the cell index is ``v // 100``
    (capped at the last cell) and the centre is ``index * 100 + 50``.

    Args:
        x: Raw x coordinate (int or numeric string).
        y: Raw y coordinate (int or numeric string).

    Returns:
        tuple: ``(center_x, center_y)``.
    """
    step = config.CELL_SIZE
    last = config.GRID_CELLS - 1

    def _center(value):
        value = min(max(float(value), config.COORD_MIN), config.COORD_MAX)
        index = min(int(value) // step, last)
        return index * step + step // 2

    return _center(x), _center(y)


def to_grid_point(x, y):
    """Snap raw coordinates to the nearest street intersection.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        tuple: ``(grid_x, grid_y)`` with both values multiples of 100.
    """
    step = config.CELL_SIZE

    def _snap(value):
        value = min(max(float(value), config.COORD_MIN), config.COORD_MAX)
        snapped = int(math.floor(value / step + 0.5)) * step
        return min(max(snapped, 0), config.MAP_SIZE)

    return _snap(x), _snap(y)


def cell_access(center):
    """Return the four ways into a cell centre from the street grid.

    Each entry is ``(corner, mid)``: ``corner`` is one of the four cell
    corner intersections and ``mid`` is the midpoint of the cell edge that
    joins the corner to the centre's column (a point on the street).

    Args:
        center: Cell centre ``(x, y)``.

    Returns:
        list[tuple]: Pairs of ``(corner, mid)``.
    """
    cx, cy = center
    half = config.CELL_SIZE // 2
    access = []
    for x0 in (cx - half, cx + half):
        for y0 in (cy - half, cy + half):
            access.append(((x0, y0), (cx, y0)))
    return access


def segment_endpoints(point):
    """Return the intersections bounding the street that ``point`` lies on.

    Args:
        point: A road point (exactly one coordinate a multiple of 100).

    Returns:
        list[tuple]: The two intersections at either end of the segment.
    """
    step = config.CELL_SIZE
    limit = config.MAP_SIZE
    x, y = point
    if x % step == 0:
        low = y - y % step
        return [(x, low), (x, min(low + step, limit))]
    if y % step == 0:
        low = x - x % step
        return [(low, y), (min(low + step, limit), y)]
    return [to_grid_point(x, y)]


def manhattan(a, b):
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def route_distance(nodes):
    """Return the total travelled length along a list of consecutive points.

    Args:
        nodes: Sequence of (x, y) points, each axis-adjacent to the previous.

    Returns:
        int: Sum of Manhattan distances between consecutive points.
    """
    return sum(manhattan(a, b) for a, b in zip(nodes, nodes[1:]))


class PathPlanner:
    """Dijkstra-based planner over the street network.

    The search state is ``(node, last_direction)`` so that right-angle turns
    can be penalised, which favours straight streets. Intersections occupied
    by other riders receive an extra cost so that routes spread out.
    """

    def plan(self, start, goal, occupied=None):
        """Compute a street route between two intersections.

        Args:
            start: Starting intersection (x, y).
            goal: Destination intersection (x, y).
            occupied: Optional iterable of intersections occupied by riders.

        Returns:
            list: Intersections to visit, excluding ``start`` and ending with
            ``goal``. Empty if ``start == goal``.

        Raises:
            ValueError: If either point is not an intersection.
            RuntimeError: If no route exists (should not happen on the grid).
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if not is_intersection(*start) or not is_intersection(*goal):
            raise ValueError(
                f"Route endpoints must be intersections: {start} -> {goal}")
        if start == goal:
            return []

        blocked = set(occupied or ())
        step = config.CELL_SIZE
        counter = itertools.count()
        start_state = (start, None)
        best = {start_state: 0.0}
        parent = {}
        heap = [(0.0, next(counter), start_state)]
        end_state = None

        while heap:
            cost, _, state = heapq.heappop(heap)
            if cost > best.get(state, math.inf):
                continue
            node, last_dir = state
            if node == goal:
                end_state = state
                break
            for direction in DIRECTIONS:
                nxt = (node[0] + direction[0] * step,
                       node[1] + direction[1] * step)
                if not is_within_map(*nxt):
                    continue
                extra = 1.0
                if last_dir is not None and direction != last_dir:
                    extra += config.TURN_PENALTY
                if nxt in blocked and nxt != goal:
                    extra += config.OCCUPIED_PENALTY
                new_state = (nxt, direction)
                new_cost = cost + extra
                if new_cost < best.get(new_state, math.inf):
                    best[new_state] = new_cost
                    parent[new_state] = state
                    heapq.heappush(heap, (new_cost, next(counter), new_state))

        if end_state is None:
            raise RuntimeError(f"No route from {start} to {goal}")

        path = []
        state = end_state
        while state != start_state:
            path.append(state[0])
            state = parent[state]
        path.reverse()
        return path

    @staticmethod
    def _start_options(point):
        """Return ``(intersection, head)`` pairs for leaving ``point``.

        ``head`` lists the points to traverse before reaching the
        intersection.
        """
        if is_intersection(*point):
            return [(point, [])]
        if is_cell_center(*point):
            return [(corner, [mid, corner])
                    for corner, mid in cell_access(point)]
        if is_on_road(*point):
            return [(end, [end]) for end in segment_endpoints(point)]

        # Off-road point: first move to the nearest street, then follow it.
        step = config.CELL_SIZE
        x, y = point
        x_line = int(math.floor(x / step + 0.5)) * step
        y_line = int(math.floor(y / step + 0.5)) * step
        options = []
        for road_point in ((x, y_line), (x_line, y)):
            if road_point == point or not is_within_map(*road_point):
                continue
            for end in segment_endpoints(road_point):
                options.append((end, [road_point, end]))
        return options

    @staticmethod
    def _goal_options(point):
        """Return ``(intersection, tail)`` pairs for arriving at ``point``.

        ``tail`` lists the points traversed after reaching the intersection.
        """
        if is_intersection(*point):
            return [(point, [])]
        if is_cell_center(*point):
            return [(corner, [mid, point])
                    for corner, mid in cell_access(point)]
        return [(end, [point]) for end in segment_endpoints(point)]

    def plan_any(self, start, goal, occupied=None):
        """Compute a route between any two points on the map.

        Endpoints may be intersections, cell centres or road points. The
        cheapest combination of entry and exit corners is chosen.

        Args:
            start: Current position (x, y).
            goal: Destination (x, y).
            occupied: Optional iterable of intersections occupied by riders.

        Returns:
            list: Ordered points to visit, excluding ``start``.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        best = None
        for s_node, head in self._start_options(start):
            for g_node, tail in self._goal_options(goal):
                path = self.plan(s_node, g_node, occupied)
                nodes = head + path + tail
                cost = route_distance([start] + nodes)
                if best is None or cost < best[0]:
                    best = (cost, nodes)
        return best[1]
