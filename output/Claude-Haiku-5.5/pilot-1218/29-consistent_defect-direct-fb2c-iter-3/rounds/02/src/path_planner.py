"""Grid-based path planning on the 8x8 street network.

Streets are the lines x = k*100 and y = k*100 for k = 0..8. Intersections
are the lattice points (k*100, m*100). Every route is a sequence of
axis-aligned moves between neighbouring intersections, so riders always
travel along streets. Horizontal moves are preferred during the search.
Other riders' positions can be passed as ``avoid`` to reduce path
conflicts; if that makes the route impossible, the planner falls back to
an unrestricted route to avoid deadlock.
"""

from collections import deque

MAP_SIZE = 800
CELL_SIZE = 100


class PathPlanner:
    """Plans street-following routes between map points."""

    def __init__(self, map_size=MAP_SIZE, cell_size=CELL_SIZE):
        """Create a planner for a square map.

        Args:
            map_size: Side length of the map in units.
            cell_size: Side length of one grid cell in units.
        """
        self.map_size = map_size
        self.cell_size = cell_size
        self.directions = (
            (cell_size, 0),
            (-cell_size, 0),
            (0, cell_size),
            (0, -cell_size),
        )

    def plan(self, start, goal, avoid=None):
        """Plan a route from ``start`` to ``goal`` along the streets.

        Args:
            start: (x, y) starting point.
            goal: (x, y) destination point.
            avoid: Optional iterable of intersection nodes to avoid.

        Returns:
            List of waypoints in order, excluding ``start`` and ending at
            ``goal``. An empty list means the start is already the goal.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        avoid_set = set(avoid or ())
        start_node, prefix = self._snap_start(start)
        goal_node, suffix = self._snap_goal(goal)
        nodes = self._search(start_node, goal_node, avoid_set)
        if nodes is None:
            nodes = self._search(start_node, goal_node, set())
        if nodes is None:
            return [goal]
        return prefix + nodes[1:] + suffix

    def plan_multi(self, start, stops, avoid=None):
        """Plan a continuous route visiting several stops in order.

        Args:
            start: (x, y) starting point.
            stops: Sequence of (x, y) destinations, visited in order.
            avoid: Optional iterable of intersection nodes to avoid.

        Returns:
            Combined list of waypoints excluding ``start``.
        """
        waypoints = []
        current = start
        for stop in stops:
            leg = self.plan(current, stop, avoid)
            waypoints.extend(leg)
            current = stop
        return waypoints

    @staticmethod
    def path_length(start, waypoints):
        """Return the total Manhattan length of a waypoint route."""
        total = 0
        current = start
        for point in waypoints:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = point
        return total

    def nearest_intersection(self, point):
        """Return the intersection nearest to ``point``."""
        return (self._snap_axis(point[0]), self._snap_axis(point[1]))

    def _snap_axis(self, value):
        """Round a coordinate to the nearest grid line within the map."""
        snapped = int(round(value / self.cell_size)) * self.cell_size
        return max(0, min(snapped, self.map_size))

    def _snap_start(self, point):
        """Return (node, prefix) for the start point."""
        node = self.nearest_intersection(point)
        prefix = [] if node == point else [node]
        return node, prefix

    def _snap_goal(self, point):
        """Return (node, suffix) for the goal point."""
        node = self.nearest_intersection(point)
        suffix = [] if node == point else [point]
        return node, suffix

    def _search(self, start, goal, avoid):
        """Breadth-first search over the intersection lattice.

        Args:
            start: Starting intersection.
            goal: Target intersection.
            avoid: Intersections that may not be entered (goal excepted).

        Returns:
            List of intersections from start to goal inclusive, or None.
        """
        if start == goal:
            return [start]
        parents = {start: None}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            if current == goal:
                break
            for dx, dy in self.directions:
                nxt = (current[0] + dx, current[1] + dy)
                if not (0 <= nxt[0] <= self.map_size and 0 <= nxt[1] <= self.map_size):
                    continue
                if nxt in parents:
                    continue
                if nxt in avoid and nxt != goal:
                    continue
                parents[nxt] = current
                queue.append(nxt)
        if goal not in parents:
            return None
        path = []
        node = goal
        while node is not None:
            path.append(node)
            node = parents[node]
        path.reverse()
        return path
