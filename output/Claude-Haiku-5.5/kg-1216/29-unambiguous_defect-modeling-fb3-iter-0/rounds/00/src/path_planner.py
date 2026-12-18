"""Grid-based path planning on the street network.

Riders travel on a lattice with spacing ``STEP``. Only lattice points lying
on streets are passable, plus the goal point itself. The planner uses
Dijkstra's algorithm over ``(node, direction)`` states so that right-angle
turns are penalised and straight, street-aligned routes are preferred.

Special cases:
* Rider directly above/below (or left/right of) the target: a straight
  segment is returned when every point on it is a street.
* Multi-destination routes: :meth:`PathPlanner.plan_route` chains segments
  through successive stops.
* Conflicts and deadlocks: riders do not block one another, so they can share
  streets without waiting, which rules out deadlock by construction.
"""

import heapq
import math

from grid import MAP_SIZE, STEP, is_road

TURN_PENALTY = 0.5
NO_DIRECTION = -1
_DIRECTIONS = ((STEP, 0), (0, STEP), (-STEP, 0), (0, -STEP))


class PathPlanner:
    """Plan street-following routes on the 800x800 map."""

    def __init__(self, step=STEP, turn_penalty=TURN_PENALTY):
        """Create a planner.

        Args:
            step: Lattice spacing in map units.
            turn_penalty: Extra cost charged for each right-angle turn.
        """
        self.step = step
        self.turn_penalty = turn_penalty

    def plan(self, start, goal):
        """Compute a route from ``start`` to ``goal``.

        Args:
            start: Tuple ``(x, y)`` of the current position.
            goal: Tuple ``(x, y)`` of the destination.

        Returns:
            A list of waypoints from ``start`` (exclusive) to ``goal``
            (inclusive). An empty list if already there, or ``None`` if the
            goal cannot be reached.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        straight = self._straight_path(start, goal)
        if straight is not None:
            return straight
        return self._dijkstra(start, goal)

    def plan_route(self, start, stops):
        """Plan a route that visits ``stops`` in order.

        Args:
            start: Starting position.
            stops: Ordered list of destination points.

        Returns:
            Concatenated waypoint list, or ``None`` if any leg is unreachable.
        """
        points = []
        current = start
        for stop in stops:
            leg = self.plan(current, stop)
            if leg is None:
                return None
            points.extend(leg)
            current = stop
        return points

    @staticmethod
    def path_length(start, points):
        """Return the total Manhattan length of a waypoint sequence.

        Args:
            start: Starting position.
            points: Waypoints in travel order.

        Returns:
            Total distance in map units.
        """
        total = 0
        current = start
        for point in points:
            total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = point
        return total

    def _straight_path(self, start, goal):
        """Return a straight street path if start and goal are aligned.

        Args:
            start: Starting position.
            goal: Destination position.

        Returns:
            Waypoint list, or ``None`` if not aligned or the segment leaves
            the street network.
        """
        sx, sy = start
        gx, gy = goal
        if sx != gx and sy != gy:
            return None
        if (abs(gx - sx) + abs(gy - sy)) % self.step != 0:
            return None
        step_x = (gx > sx) - (gx < sx)
        step_y = (gy > sy) - (gy < sy)
        path = []
        x, y = sx, sy
        while (x, y) != (gx, gy):
            x += step_x * self.step
            y += step_y * self.step
            if (x, y) != goal and not is_road(x, y):
                return None
            path.append((x, y))
        return path

    def _passable(self, node, goal):
        """Return True if ``node`` may be entered while routing to ``goal``.

        Args:
            node: Candidate lattice point.
            goal: Destination point (always enterable).

        Returns:
            True for the goal or any street point.
        """
        return node == goal or is_road(node[0], node[1])

    def _dijkstra(self, start, goal):
        """Run Dijkstra's algorithm over ``(node, direction)`` states.

        Args:
            start: Starting lattice point.
            goal: Destination lattice point.

        Returns:
            Waypoint list from ``start`` to ``goal``, or ``None``.
        """
        best = {(start, NO_DIRECTION): 0.0}
        previous = {}
        heap = [(0.0, start, NO_DIRECTION)]
        while heap:
            cost, node, direction = heapq.heappop(heap)
            state = (node, direction)
            if cost > best.get(state, math.inf):
                continue
            if node == goal:
                return self._rebuild(previous, state)
            for new_dir, (dx, dy) in enumerate(_DIRECTIONS):
                nxt = (node[0] + dx, node[1] + dy)
                if not (0 <= nxt[0] <= MAP_SIZE and 0 <= nxt[1] <= MAP_SIZE):
                    continue
                if not self._passable(nxt, goal):
                    continue
                step_cost = 1.0
                if direction != NO_DIRECTION and new_dir != direction:
                    step_cost += self.turn_penalty
                new_cost = cost + step_cost
                new_state = (nxt, new_dir)
                if new_cost < best.get(new_state, math.inf):
                    best[new_state] = new_cost
                    previous[new_state] = state
                    heapq.heappush(heap, (new_cost, nxt, new_dir))
        return None

    @staticmethod
    def _rebuild(previous, end_state):
        """Reconstruct the waypoint list from the predecessor map.

        Args:
            previous: Mapping from state to predecessor state.
            end_state: The final ``(node, direction)`` state.

        Returns:
            Ordered list of nodes, excluding the initial start state.
        """
        nodes = []
        current = end_state
        while current in previous:
            nodes.append(current[0])
            current = previous[current]
        nodes.reverse()
        return nodes
