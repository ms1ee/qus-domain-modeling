"""Grid-based path planning for the food delivery simulator.

Coordinate model
----------------
The map is 800 x 800 units divided into an 8 x 8 grid of 100 x 100 cells.

* Streets run along the lines ``x % 100 == 0`` and ``y % 100 == 0``.  Street
  intersections form a 9 x 9 lattice of nodes from 0 to 800.
* Restaurants and customers sit at cell centres
  (``x % 100 == 50`` and ``y % 100 == 50``), computed with
  ``center = (value // 100) * 100 + 50``.
* Riders spawn on cell-centre road points (``x % 100 == 50`` and
  ``y % 100 == 50``), which are not integer-hundred points and so do not
  coincide with the intersection lattice.
* Each location is reached through the bottom street of its cell (its
  *entrance*), so every route stays on the street network.  Riders never
  leave streets except for the short final leg into a location.

Route planning is a breadth-first search over the intersection lattice, which
yields the shortest axis-aligned street route.  When a rider stands between two
intersections, both ends of its street segment are considered and the cheaper
one is used, so the rider never moves away from its destination needlessly.
Riders are non-blocking, so two riders may share a street segment without
deadlocking.
"""

from collections import deque

import config

STEP = config.NODE_STEP
HALF = config.CELL_CENTER_OFFSET
CELL = config.CELL_SIZE
MAX_COORD = config.MAP_SIZE
MAX_CELL_INDEX = config.GRID_SIZE - 1
_NEIGHBOUR_STEPS = ((STEP, 0), (-STEP, 0), (0, STEP), (0, -STEP))


def _sign(value):
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


class PathPlanner:
    """Pathfinding and movement helpers for riders.

    All methods are static; the class groups the grid-based algorithm and its
    special-case handling (entrances, node selection, multi-destination routes).
    """

    # ------------------------------------------------------------------
    # Coordinate helpers
    # ------------------------------------------------------------------
    @staticmethod
    def clamp(value):
        """Clamp a coordinate into the valid map range ``[0, MAP_SIZE]``."""
        return max(0, min(MAX_COORD, int(value)))

    @staticmethod
    def snap_to_cell_center(x, y):
        """Convert arbitrary input coordinates to the centre of their cell.

        Args:
            x: Input x coordinate (0-800).
            y: Input y coordinate (0-800).

        Returns:
            Tuple ``(center_x, center_y)`` of the containing cell centre.
            Boundary values (e.g. 800) are placed in the last cell.
        """
        cell_x = min(PathPlanner.clamp(x) // CELL, MAX_CELL_INDEX)
        cell_y = min(PathPlanner.clamp(y) // CELL, MAX_CELL_INDEX)
        return (cell_x * CELL + HALF, cell_y * CELL + HALF)

    @staticmethod
    def is_location(point):
        """Return True if ``point`` is a restaurant/customer cell centre."""
        x, y = point
        return x % STEP == HALF and y % STEP == HALF

    @staticmethod
    def is_node(point):
        """Return True if ``point`` is a street intersection."""
        x, y = point
        return x % STEP == 0 and y % STEP == 0

    @staticmethod
    def is_road(point):
        """Return True if ``point`` lies on a street but is not an intersection or location."""
        x, y = point
        on_street = x % STEP == 0 or y % STEP == 0
        return on_street and not PathPlanner.is_node(point) and not PathPlanner.is_location(point)

    @staticmethod
    def entrance(location):
        """Return the street point at the bottom edge of a location's cell."""
        x, y = location
        return (x, y - HALF)

    @staticmethod
    def access_node(location):
        """Return the intersection that anchors a location's entrance."""
        x, y = location
        return (x - HALF, y - HALF)

    @staticmethod
    def snap_to_node(point):
        """Snap a street point to the intersection at its left/bottom end.

        Raises:
            ValueError: If the point is not on a street.
        """
        x, y = point
        if y % STEP == 0:
            return ((x // STEP) * STEP, y)
        if x % STEP == 0:
            return (x, (y // STEP) * STEP)
        raise ValueError(f"point {point} is not on a street")

    @staticmethod
    def street_endpoints(point):
        """Return the intersections at both ends of the street segment holding ``point``.

        Raises:
            ValueError: If the point is not on a street.
        """
        x, y = point
        if y % STEP == 0:
            left = (x // STEP) * STEP
            ends = [(left, y)]
            if x % STEP != 0:
                ends.append((left + STEP, y))
        elif x % STEP == 0:
            bottom = (y // STEP) * STEP
            ends = [(x, bottom)]
            if y % STEP != 0:
                ends.append((x, bottom + STEP))
        else:
            raise ValueError(f"point {point} is not on a street")
        return [e for e in ends if 0 <= e[0] <= MAX_COORD and 0 <= e[1] <= MAX_COORD]

    @staticmethod
    def spawn_point(index):
        """Return a deterministic road point used to spawn a rider.

        Spawn points are the 8 x 8 cell centres (50, 150, ..., 750), which are
        road points under the PRD rule that integer-hundred points are the
        restaurant/customer positions and all other points are roads.

        Args:
            index: Zero-based spawn index.

        Returns:
            Tuple ``(x, y)`` of integer coordinates in the range 50-750.
        """
        centers = [HALF + i * CELL for i in range(config.GRID_SIZE)]
        columns = len(centers)
        idx = index % (columns * columns)
        return (centers[idx % columns], centers[idx // columns])

    @staticmethod
    def manhattan(a, b):
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    # ------------------------------------------------------------------
    # Grid search
    # ------------------------------------------------------------------
    @staticmethod
    def _grid_bfs(source, target):
        """Breadth-first search over street intersections.

        Args:
            source: Starting intersection.
            target: Destination intersection.

        Returns:
            List of intersections from ``source`` to ``target`` inclusive.
        """
        if source == target:
            return [source]
        previous = {source: None}
        queue = deque([source])
        while queue:
            current = queue.popleft()
            for dx, dy in _NEIGHBOUR_STEPS:
                nxt = (current[0] + dx, current[1] + dy)
                if not (0 <= nxt[0] <= MAX_COORD and 0 <= nxt[1] <= MAX_COORD):
                    continue
                if nxt in previous:
                    continue
                previous[nxt] = current
                if nxt == target:
                    path = [nxt]
                    while previous[path[-1]] is not None:
                        path.append(previous[path[-1]])
                    path.reverse()
                    return path
                queue.append(nxt)
        raise ValueError(f"no street route from {source} to {target}")

    # ------------------------------------------------------------------
    # Route planning
    # ------------------------------------------------------------------
    @staticmethod
    def plan(start, goal):
        """Plan a street route from ``start`` to ``goal``.

        Special cases handled:
            * ``start`` is a location: leave through its entrance first.
            * ``start`` is a road point between intersections: choose the
              cheaper of the two segment endpoints as the first node.
            * ``goal`` is a location: finish through the goal's entrance.

        Args:
            start: Current position ``(x, y)``.
            goal: Destination ``(x, y)``.

        Returns:
            List of waypoints in travel order, excluding ``start``.  Each
            consecutive pair differs in exactly one coordinate.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []

        waypoints = []
        current = start

        if PathPlanner.is_location(current):
            entry = PathPlanner.entrance(current)
            waypoints.append(entry)
            current = entry

        if PathPlanner.is_location(goal):
            target = PathPlanner.access_node(goal)
            tail = [PathPlanner.entrance(goal), goal]
        else:
            target = PathPlanner.snap_to_node(goal)
            tail = [goal] if target != goal else []

        if PathPlanner.is_node(current):
            candidates = [current]
        else:
            candidates = PathPlanner.street_endpoints(current)

        best = None
        for node in candidates:
            hops = PathPlanner._grid_bfs(node, target)
            cost = PathPlanner.manhattan(current, node) + PathPlanner.path_length(node, hops[1:])
            if best is None or cost < best[0]:
                best = (cost, node, hops)
        _, node, hops = best

        if node != current:
            waypoints.append(node)
        waypoints.extend(hops[1:])
        waypoints.extend(tail)
        return waypoints

    @staticmethod
    def route_points(start, restaurant, customer):
        """Build the full multi-destination route: start -> restaurant -> customer.

        Returns:
            List of points including ``start`` as the first element.
        """
        points = [start]
        points.extend(PathPlanner.plan(start, restaurant))
        points.extend(PathPlanner.plan(restaurant, customer))
        return points

    @staticmethod
    def path_length(start, waypoints):
        """Return the total travel distance from ``start`` through ``waypoints``."""
        total = 0
        current = start
        for point in waypoints:
            total += PathPlanner.manhattan(current, point)
            current = point
        return total

    @staticmethod
    def route_length(start, goal):
        """Return the street distance from ``start`` to ``goal``."""
        return PathPlanner.path_length(start, PathPlanner.plan(start, goal))

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    @staticmethod
    def advance(position, waypoints, speed):
        """Move along waypoints by up to ``speed`` units.

        Args:
            position: Current ``(x, y)``.
            waypoints: Remaining waypoint list.
            speed: Distance that may be travelled this tick.

        Returns:
            Tuple ``(x, y, remaining_waypoints)``.
        """
        x, y = position
        remaining = int(speed)
        pending = list(waypoints)
        while remaining > 0 and pending:
            tx, ty = pending[0]
            dx = tx - x
            dy = ty - y
            distance = abs(dx) + abs(dy)
            if distance <= remaining:
                x, y = tx, ty
                remaining -= distance
                pending.pop(0)
            else:
                step_x = min(abs(dx), remaining)
                x += _sign(dx) * step_x
                remaining -= step_x
                step_y = min(abs(dy), remaining)
                y += _sign(dy) * step_y
                remaining -= step_y
        return x, y, pending
