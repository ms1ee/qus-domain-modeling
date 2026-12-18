"""Grid-based path planning with a preference for street cells.

The planner runs Dijkstra's algorithm over the 8x8 cell lattice. Entering a
street cell costs less than entering a block cell, right-angle turns carry a
small penalty (so straight runs are preferred), and cells occupied by other
riders carry a penalty instead of being blocked, which avoids deadlocks.
"""

import heapq
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Tuple

from grid import CELL_SIZE, Grid, Point, cell_index, manhattan, validate_point

logger = logging.getLogger(__name__)

NO_DIRECTION = -1
DIRECTIONS: Tuple[Point, ...] = ((1, 0), (-1, 0), (0, 1), (0, -1))
_BLOCK_COST = 2
_STREET_COST = 1


@dataclass
class Path:
    """A planned route.

    Attributes:
        waypoints: Points to visit in order, excluding the start.
        total_distance: Length of the route in map units.
    """

    waypoints: List[Point] = field(default_factory=list)
    total_distance: int = 0


def _cell_center(gx: int, gy: int) -> Point:
    """Return the center point of a cell index."""
    return gx * CELL_SIZE + CELL_SIZE // 2, gy * CELL_SIZE + CELL_SIZE // 2


class PathPlanner:
    """Computes street-preferring routes between two map coordinates."""

    def __init__(
        self,
        grid: Optional[Grid] = None,
        prefer_streets: bool = True,
        turn_penalty: int = 1,
        occupied_penalty: int = 3,
    ) -> None:
        """Create a planner.

        Args:
            grid: Grid to plan on; a new 8x8 grid is created when omitted.
            prefer_streets: When True, street cells are cheaper to enter.
            turn_penalty: Extra cost applied to each right-angle turn.
            occupied_penalty: Extra cost for entering a cell held by another rider.
        """
        self.grid = grid if grid is not None else Grid()
        self.prefer_streets = prefer_streets
        self.turn_penalty = turn_penalty
        self.occupied_penalty = occupied_penalty

    def plan(
        self,
        start: Point,
        goal: Point,
        occupied: Optional[Iterable[Point]] = None,
    ) -> Path:
        """Compute a route from ``start`` to ``goal``.

        If the start is not a cell center, the first waypoint is the center of
        the start cell so that all movement follows grid lines.

        Args:
            start: Starting coordinate (0-800).
            goal: Destination coordinate (0-800).
            occupied: Grid cell indices currently occupied by other riders.

        Returns:
            A ``Path`` whose waypoints exclude the start point.

        Raises:
            ValueError: If a coordinate is invalid.
            RuntimeError: If no route exists (should not happen on this grid).
        """
        validate_point(start[0], start[1])
        validate_point(goal[0], goal[1])
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        start_cell = cell_index(start[0], start[1])
        goal_cell = cell_index(goal[0], goal[1])

        if start_cell == goal_cell:
            if start == goal:
                return Path([], 0)
            return Path([goal], manhattan(start, goal))

        start_center = _cell_center(*start_cell)
        lead: List[Point] = [] if start == start_center else [start_center]
        lead_distance = manhattan(start, start_center) if lead else 0

        blocked = set(occupied) if occupied else set()
        start_state = (start_cell[0], start_cell[1], NO_DIRECTION)
        best_cost: Dict[Tuple[int, int, int], int] = {start_state: 0}
        previous: Dict[Tuple[int, int, int], Tuple[int, int, int]] = {}
        heap: List[Tuple[int, Tuple[int, int, int]]] = [(0, start_state)]
        end_state: Optional[Tuple[int, int, int]] = None

        while heap:
            cost, state = heapq.heappop(heap)
            if cost > best_cost.get(state, float("inf")):
                continue
            cx, cy, cdir = state
            if (cx, cy) == goal_cell:
                end_state = state
                break
            for dir_index, (dx, dy) in enumerate(DIRECTIONS):
                nx, ny = cx + dx, cy + dy
                if not self.grid.in_bounds(nx, ny):
                    continue
                if self.prefer_streets and not self.grid.is_street_cell(nx, ny):
                    step = _BLOCK_COST
                else:
                    step = _STREET_COST
                if cdir != NO_DIRECTION and dir_index != cdir:
                    step += self.turn_penalty
                if (nx, ny) in blocked:
                    step += self.occupied_penalty
                next_state = (nx, ny, dir_index)
                next_cost = cost + step
                if next_cost < best_cost.get(next_state, float("inf")):
                    best_cost[next_state] = next_cost
                    previous[next_state] = state
                    heapq.heappush(heap, (next_cost, next_state))

        if end_state is None:
            raise RuntimeError(f"no route from {start} to {goal}")

        states = [end_state]
        while states[-1] != start_state:
            states.append(previous[states[-1]])
        states.reverse()

        centers: List[Point] = [_cell_center(gx, gy) for gx, gy, _ in states[1:]]
        waypoints = lead + centers
        total = lead_distance + len(centers) * CELL_SIZE
        return Path(waypoints=waypoints, total_distance=total)


_default_planner: Optional[PathPlanner] = None


def configure_default_planner(config: Dict[str, Any]) -> None:
    """Replace the shared planner using parameters from the configuration.

    Args:
        config: Configuration dictionary containing ``turn_penalty`` and
            ``occupied_penalty``.
    """
    global _default_planner
    _default_planner = PathPlanner(
        turn_penalty=int(config.get("turn_penalty", 1)),
        occupied_penalty=int(config.get("occupied_penalty", 3)),
    )


def get_default_planner() -> PathPlanner:
    """Return the shared ``PathPlanner``, creating it on first use."""
    global _default_planner
    if _default_planner is None:
        _default_planner = PathPlanner()
    return _default_planner
